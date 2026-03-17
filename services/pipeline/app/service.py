"""Pipeline service business logic."""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import NextflowPipeline, NextflowRun

from .config import PipelineSettings
from .schemas import (
    OutputFile,
    PipelineListResponse,
    PipelineLogEntry,
    PipelineLogsResponse,
    PipelineRunListResponse,
    PipelineRunRequest,
    PipelineRunResponse,
    PipelineTemplate,
    RegisterPipelineRequest,
    RunStatus,
)

log = structlog.get_logger()


class PipelineService:
    """Manages Nextflow pipeline registration, execution, and monitoring."""

    def __init__(self, settings: PipelineSettings) -> None:
        self.settings = settings
        self._running_processes: dict[str, asyncio.subprocess.Process] = {}

    # ── Pipeline Registration ──────────────────────────────────────

    async def list_pipelines(
        self,
        db: AsyncSession,
        org_id: uuid.UUID | None = None,
    ) -> PipelineListResponse:
        """List available pipelines (public + org-specific)."""
        query = select(NextflowPipeline)
        if org_id:
            query = query.where(
                (NextflowPipeline.is_public == True) | (NextflowPipeline.org_id == org_id)  # noqa: E712
            )
        else:
            query = query.where(NextflowPipeline.is_public == True)  # noqa: E712

        result = await db.execute(query)
        rows = result.scalars().all()

        items = [
            PipelineTemplate(
                id=row.id,
                name=row.name,
                description=row.description or "",
                pipeline_url=row.pipeline_url,
                revision=row.revision,
                pipeline_type=row.pipeline_type,
                default_params=row.default_params or {},
                resource_requirements=row.resource_requirements,
                is_public=row.is_public,
                org_id=row.org_id,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            for row in rows
        ]

        return PipelineListResponse(items=items, total=len(items))

    async def register_pipeline(
        self,
        request: RegisterPipelineRequest,
        db: AsyncSession,
    ) -> PipelineTemplate:
        """Register a custom Nextflow pipeline."""
        log.info(
            "pipeline_register",
            name=request.name,
            url=request.pipeline_url,
            org_id=str(request.org_id),
        )

        pipeline = NextflowPipeline(
            org_id=request.org_id,
            name=request.name,
            description=request.description,
            pipeline_url=request.pipeline_url,
            revision=request.revision,
            pipeline_type=request.pipeline_type.value,
            default_params=request.default_params,
            resource_requirements=request.resource_requirements,
            is_public=request.is_public,
        )
        db.add(pipeline)
        await db.flush()

        return PipelineTemplate(
            id=pipeline.id,
            name=pipeline.name,
            description=pipeline.description or "",
            pipeline_url=pipeline.pipeline_url,
            revision=pipeline.revision,
            pipeline_type=pipeline.pipeline_type,
            default_params=pipeline.default_params or {},
            resource_requirements=pipeline.resource_requirements,
            is_public=pipeline.is_public,
            org_id=pipeline.org_id,
            created_at=pipeline.created_at,
            updated_at=pipeline.updated_at,
        )

    # ── Pipeline Execution ─────────────────────────────────────────

    async def submit_run(
        self,
        request: PipelineRunRequest,
        db: AsyncSession,
    ) -> PipelineRunResponse:
        """Submit a pipeline run.

        Resolves the pipeline URL from either a registered pipeline_id or
        a direct URL, creates a DB record, and launches the Nextflow process.
        If Nextflow Tower (Seqera Platform) is configured, submits via
        the Tower API instead of a local subprocess.
        """
        pipeline_url = request.pipeline_url or ""
        pipeline_name = request.pipeline_name
        pipeline_id = request.pipeline_id

        # Resolve pipeline from registry if pipeline_id provided
        if request.pipeline_id:
            result = await db.execute(
                select(NextflowPipeline).where(NextflowPipeline.id == request.pipeline_id)
            )
            pipeline_row = result.scalar_one_or_none()
            if pipeline_row:
                pipeline_url = pipeline_row.pipeline_url
                pipeline_name = pipeline_name or pipeline_row.name
                pipeline_id = pipeline_row.id
            else:
                log.warning("pipeline_not_found", pipeline_id=str(request.pipeline_id))

        if not pipeline_url:
            raise ValueError("Either pipeline_id or pipeline_url must be provided")

        if not pipeline_name:
            pipeline_name = pipeline_url.rsplit("/", 1)[-1]

        # Create unique work and output directories
        session_id = str(uuid.uuid4())[:8]
        work_dir = os.path.join(self.settings.nextflow_work_dir, session_id)
        output_dir = os.path.join(self.settings.nextflow_output_dir, session_id)

        run = NextflowRun(
            org_id=request.org_id,
            project_id=request.project_id,
            pipeline_id=pipeline_id,
            pipeline_name=pipeline_name,
            pipeline_url=pipeline_url,
            revision=request.revision,
            params=request.params,
            config_overrides=request.config_overrides,
            status=RunStatus.SUBMITTED.value,
            session_id=session_id,
            work_dir=work_dir,
            output_dir=output_dir,
            started_by=request.started_by,
        )
        db.add(run)
        await db.flush()

        log.info(
            "pipeline_run_submitted",
            run_id=str(run.id),
            pipeline_name=pipeline_name,
            pipeline_url=pipeline_url,
        )

        # Launch via Tower API or local subprocess
        if self.settings.nf_tower_api_url and self.settings.nf_tower_access_token:
            await self._submit_via_tower(run, request)
        else:
            await self._submit_via_subprocess(run, request)

        run.status = RunStatus.RUNNING.value
        run.started_at = datetime.now(UTC)
        await db.flush()

        return self._row_to_response(run)

    async def _submit_via_tower(
        self,
        run: NextflowRun,
        request: PipelineRunRequest,
    ) -> None:
        """Submit pipeline to Nextflow Tower / Seqera Platform API."""
        tower_url = self.settings.nf_tower_api_url.rstrip("/")
        headers = {
            "Authorization": f"Bearer {self.settings.nf_tower_access_token}",
            "Content-Type": "application/json",
        }

        launch_payload: dict[str, Any] = {
            "launch": {
                "pipeline": run.pipeline_url,
                "revision": run.revision,
                "workDir": run.work_dir,
                "paramsText": _dict_to_nextflow_params(request.params),
                "resume": request.resume,
                "profile": [request.profile] if request.profile else [],
            }
        }

        if self.settings.nf_tower_workspace_id:
            workspace_path = f"/orgs/-/workspaces/{self.settings.nf_tower_workspace_id}"
        else:
            workspace_path = ""

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{tower_url}{workspace_path}/workflow/launch",
                json=launch_payload,
                headers=headers,
            )
            resp.raise_for_status()
            result = resp.json()
            run.session_id = result.get("workflowId", run.session_id)

        log.info("pipeline_submitted_tower", run_id=str(run.id), workflow_id=run.session_id)

    async def _submit_via_subprocess(
        self,
        run: NextflowRun,
        request: PipelineRunRequest,
    ) -> None:
        """Launch Nextflow pipeline as a local subprocess."""
        os.makedirs(run.work_dir or "/tmp/nf-work", exist_ok=True)
        os.makedirs(run.output_dir or "/tmp/nf-out", exist_ok=True)

        cmd = [
            self.settings.nextflow_binary,
            "run",
            run.pipeline_url,
            "-revision", run.revision,
            "-work-dir", run.work_dir or "/tmp/nf-work",
            "--outdir", run.output_dir or "/tmp/nf-out",
            "-profile", request.profile,
            "-with-trace",
            "-with-report",
        ]

        if request.resume:
            cmd.append("-resume")

        # Add parameters
        for key, value in request.params.items():
            cmd.extend([f"--{key}", str(value)])

        log_path = os.path.join(run.output_dir or "/tmp/nf-out", "nextflow.log")
        run.log_url = log_path

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=run.work_dir,
            )
            self._running_processes[str(run.id)] = process
            log.info(
                "pipeline_subprocess_launched",
                run_id=str(run.id),
                pid=process.pid,
            )
        except FileNotFoundError:
            log.error(
                "nextflow_binary_not_found",
                binary=self.settings.nextflow_binary,
            )
            raise RuntimeError(
                f"Nextflow binary not found: {self.settings.nextflow_binary}"
            )

    # ── Run Status / Retrieval ─────────────────────────────────────

    async def get_run(
        self,
        run_id: uuid.UUID,
        db: AsyncSession,
    ) -> PipelineRunResponse:
        """Retrieve a pipeline run by ID, refreshing status if still running."""
        result = await db.execute(
            select(NextflowRun).where(NextflowRun.id == run_id)
        )
        row = result.scalar_one()

        # If the run is still active, refresh status
        if row.status == RunStatus.RUNNING.value:
            await self._refresh_run_status(row, db)

        return self._row_to_response(row)

    async def _refresh_run_status(
        self,
        run: NextflowRun,
        db: AsyncSession,
    ) -> None:
        """Refresh the status of a running pipeline.

        Checks either Nextflow Tower API or the local subprocess for
        current status, task counts, and resource usage.
        """
        if self.settings.nf_tower_api_url and self.settings.nf_tower_access_token:
            await self._refresh_from_tower(run)
        else:
            await self._refresh_from_subprocess(run)
        await db.flush()

    async def _refresh_from_tower(self, run: NextflowRun) -> None:
        """Refresh run status from Nextflow Tower API."""
        if not run.session_id:
            return

        tower_url = self.settings.nf_tower_api_url.rstrip("/")
        headers = {
            "Authorization": f"Bearer {self.settings.nf_tower_access_token}",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(
                    f"{tower_url}/workflow/{run.session_id}",
                    headers=headers,
                )
                resp.raise_for_status()
                data = resp.json().get("workflow", {})

            tower_status = data.get("status", "").upper()
            status_map = {
                "SUBMITTED": RunStatus.SUBMITTED.value,
                "RUNNING": RunStatus.RUNNING.value,
                "SUCCEEDED": RunStatus.SUCCEEDED.value,
                "FAILED": RunStatus.FAILED.value,
                "CANCELLED": RunStatus.CANCELLED.value,
            }
            run.status = status_map.get(tower_status, run.status)

            stats = data.get("stats", {})
            run.duration_seconds = stats.get("wallTime")
            run.cpu_hours = stats.get("computeTime", {}).get("cpu")
            run.memory_gb_hours = stats.get("computeTime", {}).get("memory")

            if data.get("errorMessage"):
                run.error_message = data["errorMessage"]

            if run.status in (RunStatus.SUCCEEDED.value, RunStatus.FAILED.value):
                completed_str = data.get("complete")
                if completed_str:
                    run.completed_at = datetime.fromisoformat(completed_str.replace("Z", "+00:00"))

        except httpx.HTTPError as exc:
            log.warning("tower_status_refresh_error", run_id=str(run.id), error=str(exc))

    async def _refresh_from_subprocess(self, run: NextflowRun) -> None:
        """Refresh run status from the local subprocess."""
        proc = self._running_processes.get(str(run.id))
        if proc is None:
            return

        if proc.returncode is not None:
            # Process has finished
            del self._running_processes[str(run.id)]
            if proc.returncode == 0:
                run.status = RunStatus.SUCCEEDED.value
            else:
                run.status = RunStatus.FAILED.value
                stderr = await proc.stderr.read() if proc.stderr else b""
                run.error_message = stderr.decode("utf-8", errors="replace")[:2000]
            run.completed_at = datetime.now(UTC)

            if run.started_at and run.completed_at:
                run.duration_seconds = (run.completed_at - run.started_at).total_seconds()

            # Parse trace file for task counts
            await self._parse_trace_file(run)

    async def _parse_trace_file(self, run: NextflowRun) -> None:
        """Parse the Nextflow trace file for task-level metrics."""
        trace_path = os.path.join(run.output_dir or "/tmp", "trace.txt")
        if not os.path.exists(trace_path):
            return

        task_counts: dict[str, int] = {
            "completed": 0,
            "failed": 0,
            "cached": 0,
            "aborted": 0,
        }
        total_cpu_hours = 0.0
        total_memory_gb_hours = 0.0

        try:
            with open(trace_path, "r") as f:
                header = f.readline().strip().split("\t")
                status_idx = header.index("status") if "status" in header else -1
                realtime_idx = header.index("realtime") if "realtime" in header else -1
                cpus_idx = header.index("cpus") if "cpus" in header else -1
                memory_idx = header.index("peak_rss") if "peak_rss" in header else -1

                for line in f:
                    fields = line.strip().split("\t")
                    if status_idx >= 0 and status_idx < len(fields):
                        status = fields[status_idx].upper()
                        if status == "COMPLETED":
                            task_counts["completed"] += 1
                        elif status == "FAILED":
                            task_counts["failed"] += 1
                        elif status == "CACHED":
                            task_counts["cached"] += 1
                        else:
                            task_counts.setdefault(status.lower(), 0)
                            task_counts[status.lower()] += 1

                    if realtime_idx >= 0 and cpus_idx >= 0 and len(fields) > max(realtime_idx, cpus_idx):
                        try:
                            realtime_ms = _parse_duration_ms(fields[realtime_idx])
                            cpus = int(fields[cpus_idx])
                            total_cpu_hours += (realtime_ms / 3_600_000.0) * cpus
                        except (ValueError, IndexError):
                            pass

                    if memory_idx >= 0 and realtime_idx >= 0 and len(fields) > max(memory_idx, realtime_idx):
                        try:
                            memory_bytes = _parse_memory_bytes(fields[memory_idx])
                            realtime_ms = _parse_duration_ms(fields[realtime_idx])
                            total_memory_gb_hours += (memory_bytes / (1024 ** 3)) * (realtime_ms / 3_600_000.0)
                        except (ValueError, IndexError):
                            pass

            run.task_counts = task_counts
            run.cpu_hours = round(total_cpu_hours, 4)
            run.memory_gb_hours = round(total_memory_gb_hours, 4)

        except (OSError, ValueError) as exc:
            log.warning("trace_parse_error", run_id=str(run.id), error=str(exc))

    # ── List Runs ──────────────────────────────────────────────────

    async def list_runs(
        self,
        project_id: uuid.UUID,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 20,
    ) -> PipelineRunListResponse:
        """List pipeline runs for a project with pagination."""
        offset = (page - 1) * page_size

        count_result = await db.execute(
            select(func.count()).select_from(NextflowRun).where(
                NextflowRun.project_id == project_id
            )
        )
        total = count_result.scalar_one()

        result = await db.execute(
            select(NextflowRun)
            .where(NextflowRun.project_id == project_id)
            .order_by(NextflowRun.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        rows = result.scalars().all()

        return PipelineRunListResponse(
            items=[self._row_to_response(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    # ── Cancel Run ─────────────────────────────────────────────────

    async def cancel_run(
        self,
        run_id: uuid.UUID,
        db: AsyncSession,
    ) -> PipelineRunResponse:
        """Cancel a running pipeline."""
        result = await db.execute(
            select(NextflowRun).where(NextflowRun.id == run_id)
        )
        row = result.scalar_one()

        if row.status not in (RunStatus.SUBMITTED.value, RunStatus.RUNNING.value):
            log.info("pipeline_cancel_no_op", run_id=str(run_id), status=row.status)
            return self._row_to_response(row)

        # Cancel via Tower API
        if self.settings.nf_tower_api_url and self.settings.nf_tower_access_token and row.session_id:
            tower_url = self.settings.nf_tower_api_url.rstrip("/")
            headers = {
                "Authorization": f"Bearer {self.settings.nf_tower_access_token}",
            }
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    await client.post(
                        f"{tower_url}/workflow/{row.session_id}/cancel",
                        headers=headers,
                    )
            except httpx.HTTPError as exc:
                log.warning("tower_cancel_error", run_id=str(run_id), error=str(exc))

        # Cancel local subprocess
        proc = self._running_processes.get(str(run_id))
        if proc and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=10.0)
            except asyncio.TimeoutError:
                proc.kill()
            del self._running_processes[str(run_id)]

        row.status = RunStatus.CANCELLED.value
        row.completed_at = datetime.now(UTC)
        if row.started_at:
            row.duration_seconds = (row.completed_at - row.started_at).total_seconds()

        await db.flush()

        log.info("pipeline_cancelled", run_id=str(run_id))
        return self._row_to_response(row)

    # ── Run Logs ───────────────────────────────────────────────────

    async def get_run_logs(
        self,
        run_id: uuid.UUID,
        db: AsyncSession,
        max_lines: int = 1000,
    ) -> PipelineLogsResponse:
        """Retrieve execution logs for a pipeline run.

        Reads from the Nextflow log file on disk or fetches from
        the Tower API.
        """
        result = await db.execute(
            select(NextflowRun).where(NextflowRun.id == run_id)
        )
        row = result.scalar_one()

        entries: list[PipelineLogEntry] = []
        total_lines = 0
        truncated = False

        # Try Tower API first
        if self.settings.nf_tower_api_url and self.settings.nf_tower_access_token and row.session_id:
            entries, total_lines, truncated = await self._fetch_tower_logs(
                row.session_id, max_lines
            )
        elif row.log_url and os.path.exists(row.log_url):
            # Read from local log file
            entries, total_lines, truncated = self._read_local_logs(
                row.log_url, max_lines
            )

        return PipelineLogsResponse(
            run_id=run_id,
            entries=entries,
            total_lines=total_lines,
            truncated=truncated,
        )

    async def _fetch_tower_logs(
        self,
        workflow_id: str,
        max_lines: int,
    ) -> tuple[list[PipelineLogEntry], int, bool]:
        """Fetch logs from Nextflow Tower API."""
        tower_url = self.settings.nf_tower_api_url.rstrip("/")
        headers = {
            "Authorization": f"Bearer {self.settings.nf_tower_access_token}",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(
                    f"{tower_url}/workflow/{workflow_id}/log",
                    headers=headers,
                )
                resp.raise_for_status()
                data = resp.json()

            log_lines = data.get("log", "").splitlines()
            total_lines = len(log_lines)
            truncated = total_lines > max_lines

            entries = []
            for line in log_lines[:max_lines]:
                parts = line.split(" ", 3)
                timestamp = parts[0] if len(parts) > 0 else ""
                level = parts[1] if len(parts) > 1 else "INFO"
                message = parts[3] if len(parts) > 3 else line
                entries.append(PipelineLogEntry(
                    timestamp=timestamp,
                    level=level.strip("[]"),
                    message=message,
                ))

            return entries, total_lines, truncated

        except httpx.HTTPError:
            return [], 0, False

    @staticmethod
    def _read_local_logs(
        log_path: str,
        max_lines: int,
    ) -> tuple[list[PipelineLogEntry], int, bool]:
        """Read logs from local Nextflow log file."""
        entries: list[PipelineLogEntry] = []
        total_lines = 0

        try:
            with open(log_path, "r") as f:
                for line_num, line in enumerate(f):
                    total_lines = line_num + 1
                    if line_num >= max_lines:
                        continue
                    stripped = line.rstrip()
                    if not stripped:
                        continue

                    # Parse Nextflow log format: "TIMESTAMP [LEVEL] message"
                    parts = stripped.split(" ", 3)
                    timestamp = parts[0] if len(parts) > 0 else ""
                    level = "INFO"
                    message = stripped

                    if len(parts) >= 3 and parts[1].startswith("["):
                        level = parts[1].strip("[]")
                        message = parts[2] if len(parts) == 3 else " ".join(parts[2:])

                    entries.append(PipelineLogEntry(
                        timestamp=timestamp,
                        level=level,
                        message=message,
                    ))

            truncated = total_lines > max_lines
            return entries, total_lines, truncated

        except OSError:
            return [], 0, False

    # ── Helpers ────────────────────────────────────────────────────

    @staticmethod
    def _row_to_response(row: NextflowRun) -> PipelineRunResponse:
        """Convert a DB model to a Pydantic response."""
        output_files = [
            OutputFile(**of)
            for of in (row.output_files or [])
        ]

        return PipelineRunResponse(
            id=row.id,
            org_id=row.org_id,
            project_id=row.project_id,
            pipeline_id=row.pipeline_id,
            pipeline_name=row.pipeline_name,
            pipeline_url=row.pipeline_url,
            revision=row.revision,
            params=row.params or {},
            status=row.status,
            session_id=row.session_id,
            work_dir=row.work_dir,
            output_dir=row.output_dir,
            log_url=row.log_url,
            started_at=row.started_at,
            completed_at=row.completed_at,
            duration_seconds=row.duration_seconds,
            cpu_hours=row.cpu_hours,
            memory_gb_hours=row.memory_gb_hours,
            error_message=row.error_message,
            task_counts=row.task_counts,
            output_files=output_files,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )


def _dict_to_nextflow_params(params: dict) -> str:
    """Convert a dict to Nextflow params YAML-like text format."""
    lines = []
    for key, value in params.items():
        if isinstance(value, bool):
            lines.append(f"{key} = {str(value).lower()}")
        elif isinstance(value, (int, float)):
            lines.append(f"{key} = {value}")
        else:
            lines.append(f'{key} = "{value}"')
    return "\n".join(lines)


def _parse_duration_ms(duration_str: str) -> float:
    """Parse a Nextflow trace duration string to milliseconds.

    Handles formats like: '1.5s', '2m 30s', '1h 15m', '500ms'
    """
    duration_str = duration_str.strip()
    if not duration_str or duration_str == "-":
        return 0.0

    total_ms = 0.0

    # Try pure numeric (already in ms)
    try:
        return float(duration_str)
    except ValueError:
        pass

    # Parse components
    import re
    parts = re.findall(r"(\d+(?:\.\d+)?)\s*(h|m|s|ms)", duration_str)
    for value_str, unit in parts:
        value = float(value_str)
        if unit == "h":
            total_ms += value * 3_600_000
        elif unit == "m":
            total_ms += value * 60_000
        elif unit == "s":
            total_ms += value * 1_000
        elif unit == "ms":
            total_ms += value

    return total_ms


def _parse_memory_bytes(memory_str: str) -> float:
    """Parse a Nextflow trace memory string to bytes.

    Handles formats like: '1 GB', '512 MB', '1024 KB'
    """
    memory_str = memory_str.strip()
    if not memory_str or memory_str == "-":
        return 0.0

    try:
        return float(memory_str)
    except ValueError:
        pass

    import re
    match = re.match(r"(\d+(?:\.\d+)?)\s*(TB|GB|MB|KB|B)", memory_str, re.IGNORECASE)
    if not match:
        return 0.0

    value = float(match.group(1))
    unit = match.group(2).upper()

    multipliers = {
        "B": 1,
        "KB": 1024,
        "MB": 1024 ** 2,
        "GB": 1024 ** 3,
        "TB": 1024 ** 4,
    }
    return value * multipliers.get(unit, 1)
