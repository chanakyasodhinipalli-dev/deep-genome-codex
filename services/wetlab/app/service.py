"""Wet-lab integration service business logic."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import structlog
from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import WetlabExperiment

from .config import WetlabSettings
from .connectors import BaseLabConnector, BenchlingConnector, ConnectorFactory
from .schemas import (
    BenchlingSyncResult,
    ConnectionStatus,
    ExperimentCreate,
    ExperimentListResponse,
    ExperimentResponse,
    ExperimentResults,
    ExperimentStatus,
    ExperimentUpdate,
    PlateLayout,
    PlatformConnection,
    ProtocolDefinition,
    ProtocolValidationResult,
    RobotStatus,
    SampleManifest,
    WetlabPlatformType,
)

logger = structlog.get_logger(__name__)


class WetlabService:
    """Manages wet-lab experiment lifecycle: creation, protocol
    validation, robot submission, monitoring, result retrieval,
    and LIMS synchronisation.
    """

    def __init__(self, settings: WetlabSettings) -> None:
        self.settings = settings

    # ── Internal helpers ──────────────────────────────────────────────

    def _get_connector(self, platform_type: WetlabPlatformType) -> BaseLabConnector:
        """Instantiate a connector for the given platform using current settings."""
        return ConnectorFactory.get_connector(
            platform_type,
            opentrons_url=self.settings.wetlab_opentrons_api_url,
            hamilton_url=self.settings.wetlab_hamilton_api_url,
            beckman_url=self.settings.wetlab_beckman_api_url,
            tecan_url=self.settings.wetlab_tecan_api_url,
            benchling_url=self.settings.wetlab_benchling_tenant_url,
            benchling_api_key=self.settings.wetlab_benchling_api_key,
            timeout=self.settings.wetlab_connector_timeout_seconds,
        )

    def _row_to_response(self, row: WetlabExperiment) -> ExperimentResponse:
        """Convert an ORM row to the API response schema."""
        protocol = ProtocolDefinition(**(row.protocol_definition or {}))
        plate_layout = (
            PlateLayout(**row.plate_layout) if row.plate_layout else None
        )
        sample_manifest = (
            SampleManifest(**row.sample_manifest) if row.sample_manifest else None
        )

        # Derive progress from experiment_parameters if stored there
        params = row.experiment_parameters or {}
        progress = float(params.get("_progress", 0.0))

        return ExperimentResponse(
            id=row.id,
            org_id=row.org_id,
            project_id=row.project_id,
            user_id=row.created_by or uuid.UUID(int=0),
            name=row.name,
            description=row.description or "",
            platform_type=row.platform_type,
            status=row.status,
            protocol_definition=protocol,
            experiment_parameters={
                k: v for k, v in params.items() if not k.startswith("_")
            },
            plate_layout=plate_layout,
            sample_manifest=sample_manifest,
            progress=progress,
            linked_analyses=row.linked_analysis_ids or [],
            robot_run_id=row.external_experiment_id,
            error_message=row.error_log,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    # ── 1. check_platform_connectivity ────────────────────────────────

    async def check_platform_connectivity(
        self, org_id: uuid.UUID, platform_type: WetlabPlatformType
    ) -> PlatformConnection:
        """Check whether a specific robot/platform is reachable."""
        logger.info(
            "platform_connectivity_check",
            org_id=str(org_id),
            platform=platform_type.value,
        )
        try:
            connector = self._get_connector(platform_type)
            connection = await connector.connect()
            return connection
        except ValueError:
            return PlatformConnection(
                platform_type=platform_type,
                api_url="",
                status=ConnectionStatus.DISCONNECTED,
                capabilities=[],
            )
        finally:
            if "connector" in locals():
                await connector.close()

    # ── 2. list_available_platforms ────────────────────────────────────

    async def list_available_platforms(
        self, org_id: uuid.UUID
    ) -> list[PlatformConnection]:
        """List all configured platforms with their connectivity status."""
        logger.info("list_platforms", org_id=str(org_id))

        platform_urls = {
            WetlabPlatformType.OPENTRONS: self.settings.wetlab_opentrons_api_url,
            WetlabPlatformType.HAMILTON: self.settings.wetlab_hamilton_api_url,
            WetlabPlatformType.BECKMAN: self.settings.wetlab_beckman_api_url,
            WetlabPlatformType.TECAN: self.settings.wetlab_tecan_api_url,
            WetlabPlatformType.BENCHLING: self.settings.wetlab_benchling_tenant_url,
        }

        results: list[PlatformConnection] = []
        for ptype, url in platform_urls.items():
            if not url:
                continue
            conn = await self.check_platform_connectivity(org_id, ptype)
            results.append(conn)

        return results

    # ── 3. validate_protocol ──────────────────────────────────────────

    async def validate_protocol(
        self,
        org_id: uuid.UUID,
        protocol: ProtocolDefinition,
        platform_type: WetlabPlatformType,
    ) -> ProtocolValidationResult:
        """Validate a protocol definition against the target platform."""
        logger.info(
            "validate_protocol",
            org_id=str(org_id),
            protocol=protocol.name,
            platform=platform_type.value,
        )
        try:
            connector = self._get_connector(platform_type)
            result = await connector.validate_protocol(protocol)
            return result
        except ValueError as exc:
            return ProtocolValidationResult(
                is_valid=False,
                errors=[str(exc)],
            )
        finally:
            if "connector" in locals():
                await connector.close()

    # ── 4. create_experiment ──────────────────────────────────────────

    async def create_experiment(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        body: ExperimentCreate,
        db: AsyncSession,
    ) -> ExperimentResponse:
        """Create a new wet-lab experiment with optional protocol validation."""
        logger.info(
            "create_experiment",
            org_id=str(org_id),
            project_id=str(body.project_id),
            platform=body.platform_type.value,
        )

        # Check experiment count limit
        count_result = await db.execute(
            select(func.count(WetlabExperiment.id)).where(
                WetlabExperiment.org_id == org_id,
                WetlabExperiment.project_id == body.project_id,
            )
        )
        current_count = count_result.scalar_one()
        if current_count >= self.settings.wetlab_max_experiments_per_project:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Project has reached the maximum of "
                    f"{self.settings.wetlab_max_experiments_per_project} experiments"
                ),
            )

        # Optional protocol validation
        initial_status = ExperimentStatus.DRAFT
        if self.settings.wetlab_protocol_validation_enabled:
            validation = await self.validate_protocol(
                org_id, body.protocol_definition, body.platform_type
            )
            if validation.is_valid:
                initial_status = ExperimentStatus.VALIDATED
            else:
                logger.warning(
                    "protocol_validation_failed",
                    errors=validation.errors,
                )

        # Map schema status to ORM enum (the DB enum uses "designed" for initial)
        db_status = initial_status.value
        if db_status in ("draft", "validated"):
            db_status = "designed"

        experiment = WetlabExperiment(
            org_id=org_id,
            project_id=body.project_id,
            created_by=user_id,
            name=body.name,
            description=body.description,
            platform_type=body.platform_type.value,
            status=db_status,
            protocol_definition=body.protocol_definition.model_dump(),
            experiment_parameters={
                **body.experiment_parameters,
                "_progress": 0.0,
                "_api_status": initial_status.value,
            },
            plate_layout=body.plate_layout.model_dump() if body.plate_layout else None,
            sample_manifest=body.sample_manifest.model_dump() if body.sample_manifest else None,
            linked_analysis_ids=[],
        )
        db.add(experiment)
        await db.flush()

        logger.info(
            "experiment_created",
            experiment_id=str(experiment.id),
            status=initial_status.value,
        )
        return self._row_to_response(experiment)

    # ── 5. list_experiments ───────────────────────────────────────────

    async def list_experiments(
        self,
        org_id: uuid.UUID,
        project_id: uuid.UUID,
        db: AsyncSession,
        status_filter: ExperimentStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> ExperimentListResponse:
        """List experiments for a project with optional status filtering."""
        query = select(WetlabExperiment).where(
            WetlabExperiment.org_id == org_id,
            WetlabExperiment.project_id == project_id,
        )
        count_query = select(func.count(WetlabExperiment.id)).where(
            WetlabExperiment.org_id == org_id,
            WetlabExperiment.project_id == project_id,
        )

        if status_filter:
            query = query.where(WetlabExperiment.status == status_filter.value)
            count_query = count_query.where(
                WetlabExperiment.status == status_filter.value
            )

        total = (await db.execute(count_query)).scalar_one()

        offset = (page - 1) * page_size
        query = query.order_by(WetlabExperiment.created_at.desc())
        query = query.offset(offset).limit(page_size)

        result = await db.execute(query)
        rows = result.scalars().all()

        return ExperimentListResponse(
            items=[self._row_to_response(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
            has_more=(page * page_size) < total,
        )

    # ── 6. get_experiment ─────────────────────────────────────────────

    async def get_experiment(
        self,
        org_id: uuid.UUID,
        experiment_id: uuid.UUID,
        db: AsyncSession,
    ) -> ExperimentResponse:
        """Retrieve a single experiment by ID."""
        result = await db.execute(
            select(WetlabExperiment).where(
                WetlabExperiment.id == experiment_id,
                WetlabExperiment.org_id == org_id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Experiment {experiment_id} not found",
            )
        return self._row_to_response(row)

    # ── 7. submit_experiment ──────────────────────────────────────────

    async def submit_experiment(
        self,
        org_id: uuid.UUID,
        experiment_id: uuid.UUID,
        db: AsyncSession,
    ) -> ExperimentResponse:
        """Submit an experiment to its configured robot platform for execution."""
        result = await db.execute(
            select(WetlabExperiment).where(
                WetlabExperiment.id == experiment_id,
                WetlabExperiment.org_id == org_id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Experiment {experiment_id} not found",
            )

        submittable_statuses = {"designed", "draft", "validated"}
        if row.status not in submittable_statuses:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Experiment cannot be submitted from status '{row.status}'",
            )

        platform_type = WetlabPlatformType(row.platform_type)
        protocol = ProtocolDefinition(**(row.protocol_definition or {}))

        logger.info(
            "submit_experiment",
            experiment_id=str(experiment_id),
            platform=platform_type.value,
        )

        connector = self._get_connector(platform_type)
        try:
            run_id = await connector.submit_protocol(
                protocol, row.experiment_parameters or {}
            )
            row.external_experiment_id = run_id
            row.status = "submitted"
            logger.info(
                "experiment_submitted",
                experiment_id=str(experiment_id),
                run_id=run_id,
            )
        except Exception as exc:
            row.status = "failed"
            row.error_log = f"Submission failed: {exc}"
            logger.error(
                "experiment_submit_failed",
                experiment_id=str(experiment_id),
                error=str(exc),
            )
        finally:
            await connector.close()

        await db.flush()
        return self._row_to_response(row)

    # ── 8. cancel_experiment ──────────────────────────────────────────

    async def cancel_experiment(
        self,
        org_id: uuid.UUID,
        experiment_id: uuid.UUID,
        db: AsyncSession,
    ) -> ExperimentResponse:
        """Cancel a running or submitted experiment."""
        result = await db.execute(
            select(WetlabExperiment).where(
                WetlabExperiment.id == experiment_id,
                WetlabExperiment.org_id == org_id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Experiment {experiment_id} not found",
            )

        cancellable = {"submitted", "running"}
        if row.status not in cancellable:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Experiment in status '{row.status}' cannot be cancelled",
            )

        if row.external_experiment_id:
            platform_type = WetlabPlatformType(row.platform_type)
            connector = self._get_connector(platform_type)
            try:
                cancelled = await connector.cancel_run(row.external_experiment_id)
                if not cancelled:
                    logger.warning(
                        "robot_cancel_unsuccessful",
                        experiment_id=str(experiment_id),
                    )
            finally:
                await connector.close()

        row.status = "cancelled"
        await db.flush()

        logger.info("experiment_cancelled", experiment_id=str(experiment_id))
        return self._row_to_response(row)

    # ── 9. get_experiment_status ──────────────────────────────────────

    async def get_experiment_status(
        self,
        org_id: uuid.UUID,
        experiment_id: uuid.UUID,
        db: AsyncSession,
    ) -> RobotStatus:
        """Get real-time execution status from the robot platform."""
        result = await db.execute(
            select(WetlabExperiment).where(
                WetlabExperiment.id == experiment_id,
                WetlabExperiment.org_id == org_id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Experiment {experiment_id} not found",
            )

        platform_type = WetlabPlatformType(row.platform_type)
        connector = self._get_connector(platform_type)
        try:
            robot_status = await connector.get_status()

            # Update experiment progress based on robot feedback
            params = dict(row.experiment_parameters or {})
            if robot_status.total_steps and robot_status.current_step is not None:
                progress = (robot_status.current_step / robot_status.total_steps) * 100
                params["_progress"] = min(progress, 100.0)

            status_str = robot_status.status.value
            if status_str == "running" and row.status != "running":
                row.status = "running"
                row.started_at = row.started_at or datetime.now(UTC)
            elif status_str == "idle" and row.status == "running":
                row.status = "complete"
                row.completed_at = datetime.now(UTC)
                params["_progress"] = 100.0
            elif status_str == "error":
                row.status = "failed"
                row.error_log = robot_status.error_state

            row.experiment_parameters = params
            await db.flush()
            return robot_status

        finally:
            await connector.close()

    # ── 10. get_experiment_results ────────────────────────────────────

    async def get_experiment_results(
        self,
        org_id: uuid.UUID,
        experiment_id: uuid.UUID,
        db: AsyncSession,
    ) -> ExperimentResults:
        """Retrieve and parse results from a completed experiment."""
        result = await db.execute(
            select(WetlabExperiment).where(
                WetlabExperiment.id == experiment_id,
                WetlabExperiment.org_id == org_id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Experiment {experiment_id} not found",
            )

        if row.status != "complete":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Experiment is in status '{row.status}'; results unavailable",
            )

        if not row.external_experiment_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No robot run ID associated with this experiment",
            )

        platform_type = WetlabPlatformType(row.platform_type)
        connector = self._get_connector(platform_type)
        try:
            raw_results = await connector.get_results(row.external_experiment_id)
        finally:
            await connector.close()

        now = datetime.now(UTC)

        # Parse result data based on content
        processed_data = raw_results.get("processed_data", raw_results)
        quality_metrics = raw_results.get("quality_metrics", {})
        plate_reader_data = raw_results.get("plate_reader_data")
        qpcr_data = raw_results.get("qpcr_data")

        # Compute quality metrics if not provided
        if not quality_metrics and plate_reader_data:
            wells = list(plate_reader_data.values())
            if wells:
                values = [
                    v for v in wells if isinstance(v, (int, float))
                ]
                if values:
                    mean_val = sum(values) / len(values)
                    std_val = (
                        sum((v - mean_val) ** 2 for v in values) / len(values)
                    ) ** 0.5
                    cv_pct = (std_val / mean_val * 100) if mean_val else 0.0
                    quality_metrics = {
                        "mean": round(mean_val, 4),
                        "std": round(std_val, 4),
                        "cv_pct": round(cv_pct, 2),
                        "n_wells": len(values),
                    }

        # Store results back on the experiment row
        row.results_summary = processed_data
        row.quality_metrics = quality_metrics
        await db.flush()

        return ExperimentResults(
            experiment_id=experiment_id,
            raw_data_uri=row.results_uri or "",
            processed_data=processed_data,
            quality_metrics=quality_metrics,
            plate_reader_data=plate_reader_data,
            qpcr_data=qpcr_data,
            status="complete",
            retrieved_at=now,
        )

    # ── 11. link_analysis ─────────────────────────────────────────────

    async def link_analysis(
        self,
        org_id: uuid.UUID,
        experiment_id: uuid.UUID,
        analysis_id: uuid.UUID,
        db: AsyncSession,
    ) -> ExperimentResponse:
        """Link wet-lab experiment results to a computational analysis."""
        result = await db.execute(
            select(WetlabExperiment).where(
                WetlabExperiment.id == experiment_id,
                WetlabExperiment.org_id == org_id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Experiment {experiment_id} not found",
            )

        current_links: list[str] = [str(a) for a in (row.linked_analysis_ids or [])]
        if str(analysis_id) in current_links:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Analysis {analysis_id} is already linked to this experiment",
            )

        current_links.append(str(analysis_id))
        row.linked_analysis_ids = [uuid.UUID(a) for a in current_links]
        await db.flush()

        logger.info(
            "analysis_linked",
            experiment_id=str(experiment_id),
            analysis_id=str(analysis_id),
        )
        return self._row_to_response(row)

    # ── 12. sync_to_benchling ─────────────────────────────────────────

    async def sync_to_benchling(
        self,
        org_id: uuid.UUID,
        experiment_id: uuid.UUID,
        db: AsyncSession,
    ) -> BenchlingSyncResult:
        """Synchronise experiment data to Benchling LIMS."""
        result = await db.execute(
            select(WetlabExperiment).where(
                WetlabExperiment.id == experiment_id,
                WetlabExperiment.org_id == org_id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Experiment {experiment_id} not found",
            )

        if not self.settings.wetlab_benchling_tenant_url:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Benchling integration is not configured",
            )

        connector = BenchlingConnector(
            api_url=self.settings.wetlab_benchling_tenant_url,
            api_key=self.settings.wetlab_benchling_api_key,
            timeout=self.settings.wetlab_connector_timeout_seconds,
        )

        try:
            protocol = ProtocolDefinition(**(row.protocol_definition or {}))

            # Build content for the notebook entry
            content_parts = [
                f"# Experiment: {row.name}",
                f"**Platform:** {row.platform_type}",
                f"**Status:** {row.status}",
                f"**Protocol:** {protocol.name} v{protocol.version}",
                "",
                "## Protocol Steps",
            ]
            for step in protocol.steps:
                step_line = f"- Step {step.step_number}: {step.action}"
                if step.volume_ul:
                    step_line += f" ({step.volume_ul} uL)"
                if step.temperature_c is not None:
                    step_line += f" at {step.temperature_c}C"
                content_parts.append(step_line)

            params = row.experiment_parameters or {}
            user_params = {k: v for k, v in params.items() if not k.startswith("_")}
            if user_params:
                content_parts.append("")
                content_parts.append("## Parameters")
                for k, v in user_params.items():
                    content_parts.append(f"- **{k}:** {v}")

            content = "\n".join(content_parts)

            entry = await connector.create_notebook_entry(
                name=f"DGR Experiment: {row.name}",
                content=content,
                folder_id=params.get("benchling_folder_id"),
            )

            synced_fields = ["name", "platform_type", "status", "protocol", "parameters"]

            # Sync samples if present
            if row.sample_manifest:
                manifest = SampleManifest(**row.sample_manifest)
                if manifest.samples:
                    sample_dicts = [s.model_dump() for s in manifest.samples]
                    schema_id = params.get("benchling_schema_id", "")
                    if schema_id:
                        await connector.create_sample_entries(sample_dicts, schema_id)
                        synced_fields.append("samples")

            benchling_url = f"{self.settings.wetlab_benchling_tenant_url}/entries/{entry['id']}"

            now = datetime.now(UTC)
            return BenchlingSyncResult(
                experiment_id=experiment_id,
                benchling_entry_id=entry["id"],
                benchling_url=benchling_url,
                synced_fields=synced_fields,
                synced_at=now,
            )

        finally:
            await connector.close()
