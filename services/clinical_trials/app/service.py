"""Clinical trials integration service business logic."""

from __future__ import annotations

import statistics
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Any

import structlog
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import ClinicalTrial, ClinicalTrialCohort

from .config import ClinicalTrialSettings
from .fhir_client import FHIRClient
from .redcap_client import REDCapClient
from .schemas import (
    BiomarkerAnalysisResult,
    CDISCDomain,
    CDISCIssue,
    CDISCValidationReport,
    CDISCValidationResult,
    ClinicalTrialPhase,
    CohortCreate,
    CohortGenomicSummary,
    CohortListResponse,
    CohortResponse,
    FHIRImportRequest,
    FHIRImportResponse,
    GenomicBiomarkerResult,
    REDCapImportRequest,
    REDCapImportResponse,
    TrialCreate,
    TrialListResponse,
    TrialResponse,
    TrialStatus,
    TrialUpdate,
    VariantClassification,
)

logger = structlog.get_logger(__name__)


class ClinicalTrialService:
    """Manages clinical trial lifecycle, cohort management, FHIR/REDCap
    data import, genomic biomarker analysis, and CDISC compliance.
    """

    def __init__(self, settings: ClinicalTrialSettings) -> None:
        self.settings = settings

    # ── Internal helpers ──────────────────────────────────────────────

    def _get_fhir_client(self, endpoint_override: str = "") -> FHIRClient:
        endpoint = endpoint_override or self.settings.clinical_trials_fhir_endpoint
        if not endpoint:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="FHIR endpoint is not configured",
            )
        return FHIRClient(
            endpoint=endpoint,
            client_id=self.settings.clinical_trials_fhir_client_id,
            client_secret=self.settings.clinical_trials_fhir_client_secret,
            timeout=self.settings.clinical_trials_fhir_timeout_seconds,
        )

    def _get_redcap_client(self) -> REDCapClient:
        if not self.settings.clinical_trials_redcap_api_url:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="REDCap API is not configured",
            )
        return REDCapClient(
            api_url=self.settings.clinical_trials_redcap_api_url,
            token=self.settings.clinical_trials_redcap_api_token,
            timeout=self.settings.clinical_trials_redcap_timeout_seconds,
        )

    def _trial_to_response(self, row: ClinicalTrial) -> TrialResponse:
        """Convert ORM row to API response, adapting column differences."""
        # biomarker_panel is JSONB in the DB; normalize to list for API
        biomarker_panel_raw = row.biomarker_panel
        if isinstance(biomarker_panel_raw, dict):
            biomarker_panel = biomarker_panel_raw.get("panel", list(biomarker_panel_raw.keys()))
        elif isinstance(biomarker_panel_raw, list):
            biomarker_panel = biomarker_panel_raw
        else:
            biomarker_panel = []

        # Extract linked analyses from data_sources JSONB
        data_sources = row.data_sources or {}
        linked_analyses_raw = data_sources.get("linked_analyses", [])
        linked_analyses = [uuid.UUID(a) if isinstance(a, str) else a for a in linked_analyses_raw]

        return TrialResponse(
            id=row.id,
            org_id=row.org_id,
            project_id=row.project_id,
            trial_id=row.trial_id,
            title=row.title,
            description=row.description or "",
            phase=row.phase,
            status=row.status,
            sponsor=row.sponsor or "",
            principal_investigator=row.principal_investigator or "",
            start_date=row.start_date.date() if row.start_date else None,
            estimated_end_date=row.estimated_end_date.date() if row.estimated_end_date else None,
            indication=row.indication or "",
            target_enrollment=row.target_enrollment or 0,
            current_enrollment=row.current_enrollment or 0,
            genomic_data_types=row.genomic_data_types or [],
            biomarker_panel=biomarker_panel,
            linked_analyses=linked_analyses,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def _cohort_to_response(self, row: ClinicalTrialCohort) -> CohortResponse:
        """Convert ORM cohort row to API response."""
        # The DB model uses trial.org_id; cohort itself has no org_id column
        # We get org_id from the relationship if loaded, or from the trial
        org_id = getattr(row, "org_id", None)
        if org_id is None and hasattr(row, "trial") and row.trial:
            org_id = row.trial.org_id
        if org_id is None:
            org_id = uuid.UUID(int=0)

        return CohortResponse(
            id=row.id,
            org_id=org_id,
            trial_id=row.trial_id,
            name=row.name,
            description=row.description or "",
            criteria=row.criteria or {},
            arm_type=row.arm_type,
            biomarker_criteria=row.biomarker_criteria or {},
            genomic_inclusion_criteria=row.genomic_inclusion_criteria or {},
            patient_count=row.cohort_size or 0,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    # ── 1. create_trial ───────────────────────────────────────────────

    async def create_trial(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        body: TrialCreate,
        db: AsyncSession,
    ) -> TrialResponse:
        """Create a new clinical trial record."""
        logger.info(
            "create_trial",
            org_id=str(org_id),
            trial_id=body.trial_id,
        )

        # Check trial count limit
        count_result = await db.execute(
            select(func.count(ClinicalTrial.id)).where(
                ClinicalTrial.org_id == org_id,
            )
        )
        current_count = count_result.scalar_one()
        if current_count >= self.settings.clinical_trials_max_per_org:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Organisation has reached the maximum of "
                    f"{self.settings.clinical_trials_max_per_org} clinical trials"
                ),
            )

        # Check for duplicate trial_id (unique constraint in DB)
        dup_result = await db.execute(
            select(ClinicalTrial.id).where(
                ClinicalTrial.trial_id == body.trial_id,
            )
        )
        if dup_result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Trial with ID '{body.trial_id}' already exists",
            )

        # Convert biomarker_panel list to JSONB dict
        biomarker_jsonb = {"panel": body.biomarker_panel} if body.biomarker_panel else {}

        trial = ClinicalTrial(
            org_id=org_id,
            project_id=body.project_id,
            created_by=user_id,
            trial_id=body.trial_id,
            title=body.title,
            description=body.description,
            phase=body.phase.value,
            status=TrialStatus.PLANNING.value,
            sponsor=body.sponsor,
            principal_investigator=body.principal_investigator,
            start_date=datetime.combine(body.start_date, datetime.min.time()) if body.start_date else None,
            estimated_end_date=(
                datetime.combine(body.estimated_end_date, datetime.min.time())
                if body.estimated_end_date
                else None
            ),
            indication=body.indication,
            target_enrollment=body.target_enrollment,
            current_enrollment=0,
            genomic_data_types=body.genomic_data_types,
            biomarker_panel=biomarker_jsonb,
            data_sources={"linked_analyses": []},
        )
        db.add(trial)
        await db.flush()

        logger.info("trial_created", id=str(trial.id), trial_id=body.trial_id)
        return self._trial_to_response(trial)

    # ── 2. list_trials ────────────────────────────────────────────────

    async def list_trials(
        self,
        org_id: uuid.UUID,
        project_id: uuid.UUID | None,
        db: AsyncSession,
        phase_filter: ClinicalTrialPhase | None = None,
        status_filter: TrialStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> TrialListResponse:
        """List trials with optional filtering by project, phase, and status."""
        conditions = [ClinicalTrial.org_id == org_id]
        if project_id:
            conditions.append(ClinicalTrial.project_id == project_id)
        if phase_filter:
            conditions.append(ClinicalTrial.phase == phase_filter.value)
        if status_filter:
            conditions.append(ClinicalTrial.status == status_filter.value)

        count_query = select(func.count(ClinicalTrial.id)).where(*conditions)
        total = (await db.execute(count_query)).scalar_one()

        offset = (page - 1) * page_size
        query = (
            select(ClinicalTrial)
            .where(*conditions)
            .order_by(ClinicalTrial.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        result = await db.execute(query)
        rows = result.scalars().all()

        return TrialListResponse(
            items=[self._trial_to_response(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
            has_more=(page * page_size) < total,
        )

    # ── 3. get_trial ──────────────────────────────────────────────────

    async def get_trial(
        self,
        org_id: uuid.UUID,
        trial_id: uuid.UUID,
        db: AsyncSession,
    ) -> TrialResponse:
        """Retrieve a single trial by its internal UUID."""
        result = await db.execute(
            select(ClinicalTrial).where(
                ClinicalTrial.id == trial_id,
                ClinicalTrial.org_id == org_id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Clinical trial {trial_id} not found",
            )
        return self._trial_to_response(row)

    # ── 4. update_trial ───────────────────────────────────────────────

    async def update_trial(
        self,
        org_id: uuid.UUID,
        trial_id: uuid.UUID,
        body: TrialUpdate,
        db: AsyncSession,
    ) -> TrialResponse:
        """Update mutable fields on an existing trial."""
        result = await db.execute(
            select(ClinicalTrial).where(
                ClinicalTrial.id == trial_id,
                ClinicalTrial.org_id == org_id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Clinical trial {trial_id} not found",
            )

        update_data = body.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            if field == "status" and value is not None:
                setattr(row, field, value.value if hasattr(value, "value") else value)
            elif field == "biomarker_panel" and value is not None:
                row.biomarker_panel = {"panel": value}
            elif field == "estimated_end_date" and value is not None:
                row.estimated_end_date = datetime.combine(value, datetime.min.time())
            else:
                setattr(row, field, value)

        await db.flush()
        logger.info("trial_updated", id=str(trial_id))
        return self._trial_to_response(row)

    # ── 5. create_cohort ──────────────────────────────────────────────

    async def create_cohort(
        self,
        org_id: uuid.UUID,
        trial_id: uuid.UUID,
        body: CohortCreate,
        db: AsyncSession,
    ) -> CohortResponse:
        """Create a cohort / arm within a trial."""
        # Verify trial exists
        trial_result = await db.execute(
            select(ClinicalTrial).where(
                ClinicalTrial.id == trial_id,
                ClinicalTrial.org_id == org_id,
            )
        )
        trial_row = trial_result.scalar_one_or_none()
        if not trial_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Clinical trial {trial_id} not found",
            )

        cohort = ClinicalTrialCohort(
            trial_id=trial_id,
            name=body.name,
            description=body.description,
            criteria=body.criteria or {},
            arm_type=body.arm_type.value,
            biomarker_criteria=body.biomarker_criteria,
            genomic_inclusion_criteria=body.genomic_inclusion_criteria,
            cohort_size=0,
        )
        db.add(cohort)
        await db.flush()

        logger.info(
            "cohort_created",
            cohort_id=str(cohort.id),
            trial_id=str(trial_id),
        )

        # Build response with org_id from trial
        return CohortResponse(
            id=cohort.id,
            org_id=org_id,
            trial_id=cohort.trial_id,
            name=cohort.name,
            description=cohort.description or "",
            criteria=cohort.criteria or {},
            arm_type=cohort.arm_type,
            biomarker_criteria=cohort.biomarker_criteria or {},
            genomic_inclusion_criteria=cohort.genomic_inclusion_criteria or {},
            patient_count=cohort.cohort_size or 0,
            created_at=cohort.created_at,
            updated_at=cohort.updated_at,
        )

    # ── 6. list_cohorts ───────────────────────────────────────────────

    async def list_cohorts(
        self,
        org_id: uuid.UUID,
        trial_id: uuid.UUID,
        db: AsyncSession,
    ) -> CohortListResponse:
        """List all cohorts for a trial."""
        # First verify the trial belongs to this org
        trial_result = await db.execute(
            select(ClinicalTrial.id).where(
                ClinicalTrial.id == trial_id,
                ClinicalTrial.org_id == org_id,
            )
        )
        if not trial_result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Clinical trial {trial_id} not found",
            )

        query = select(ClinicalTrialCohort).where(
            ClinicalTrialCohort.trial_id == trial_id,
        )
        count_query = select(func.count(ClinicalTrialCohort.id)).where(
            ClinicalTrialCohort.trial_id == trial_id,
        )

        total = (await db.execute(count_query)).scalar_one()
        result = await db.execute(query.order_by(ClinicalTrialCohort.created_at))
        rows = result.scalars().all()

        items = []
        for r in rows:
            items.append(CohortResponse(
                id=r.id,
                org_id=org_id,
                trial_id=r.trial_id,
                name=r.name,
                description=r.description or "",
                criteria=r.criteria or {},
                arm_type=r.arm_type,
                biomarker_criteria=r.biomarker_criteria or {},
                genomic_inclusion_criteria=r.genomic_inclusion_criteria or {},
                patient_count=r.cohort_size or 0,
                created_at=r.created_at,
                updated_at=r.updated_at,
            ))

        return CohortListResponse(
            items=items,
            total=total,
        )

    # ── 7. import_fhir_data ───────────────────────────────────────────

    async def import_fhir_data(
        self,
        org_id: uuid.UUID,
        trial_id: uuid.UUID,
        body: FHIRImportRequest,
        db: AsyncSession,
    ) -> FHIRImportResponse:
        """Import patient and genomic data from a FHIR R4 endpoint."""
        trial_result = await db.execute(
            select(ClinicalTrial).where(
                ClinicalTrial.id == trial_id,
                ClinicalTrial.org_id == org_id,
            )
        )
        trial_row = trial_result.scalar_one_or_none()
        if not trial_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Clinical trial {trial_id} not found",
            )

        logger.info(
            "fhir_import_start",
            trial_id=str(trial_id),
            resource_types=body.resource_types,
        )

        fhir = self._get_fhir_client(body.fhir_endpoint)
        try:
            import_result = await fhir.import_cohort_data(body.cohort_filter)

            # Update enrollment count
            patient_count = import_result.resource_breakdown.get("Patient", 0)
            if patient_count > 0:
                trial_row.current_enrollment = (
                    (trial_row.current_enrollment or 0) + patient_count
                )

            # Store FHIR endpoint on the trial if not set
            if not trial_row.fhir_endpoint_url and body.fhir_endpoint:
                trial_row.fhir_endpoint_url = body.fhir_endpoint

            await db.flush()

            logger.info(
                "fhir_import_complete",
                trial_id=str(trial_id),
                imported=import_result.imported_count,
            )
            return import_result

        finally:
            await fhir.close()

    # ── 8. import_redcap_data ─────────────────────────────────────────

    async def import_redcap_data(
        self,
        org_id: uuid.UUID,
        trial_id: uuid.UUID,
        body: REDCapImportRequest,
        db: AsyncSession,
    ) -> REDCapImportResponse:
        """Import clinical data from a REDCap project."""
        trial_result = await db.execute(
            select(ClinicalTrial).where(
                ClinicalTrial.id == trial_id,
                ClinicalTrial.org_id == org_id,
            )
        )
        trial_row = trial_result.scalar_one_or_none()
        if not trial_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Clinical trial {trial_id} not found",
            )

        logger.info(
            "redcap_import_start",
            trial_id=str(trial_id),
            redcap_project=body.project_id,
        )

        redcap = self._get_redcap_client()
        now = datetime.now(UTC)
        errors: list[str] = []
        form_breakdown: dict[str, int] = {}
        imported_count = 0

        try:
            records = await redcap.export_records(
                project_id=body.project_id,
                forms=body.forms or None,
                events=body.events or None,
                filter_logic=body.filter_logic,
            )

            imported_count = len(records)

            # Count records per form
            for record in records:
                for key in record:
                    if key.endswith("_complete"):
                        form_name = key.replace("_complete", "")
                        form_breakdown[form_name] = form_breakdown.get(form_name, 0) + 1

            if not form_breakdown and records:
                form_breakdown["all_records"] = len(records)

            # Store REDCap project ID on trial
            if not trial_row.redcap_project_id:
                trial_row.redcap_project_id = body.project_id
                await db.flush()

            logger.info(
                "redcap_import_complete",
                trial_id=str(trial_id),
                imported=imported_count,
            )

        except Exception as exc:
            errors.append(f"REDCap import failed: {exc}")
            logger.error("redcap_import_error", error=str(exc))
        finally:
            await redcap.close()

        return REDCapImportResponse(
            imported_count=imported_count,
            form_breakdown=form_breakdown,
            errors=errors,
            imported_at=now,
        )

    # ── 9. get_cohort_genomic_summary ─────────────────────────────────

    async def get_cohort_genomic_summary(
        self,
        org_id: uuid.UUID,
        trial_id: uuid.UUID,
        cohort_id: uuid.UUID,
        db: AsyncSession,
    ) -> CohortGenomicSummary:
        """Perform genomic analysis of a cohort: variant frequencies,
        biomarker distributions, top mutated genes.
        """
        # Verify trial belongs to org
        trial_result = await db.execute(
            select(ClinicalTrial.id).where(
                ClinicalTrial.id == trial_id,
                ClinicalTrial.org_id == org_id,
            )
        )
        if not trial_result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Clinical trial {trial_id} not found",
            )

        # Verify cohort exists
        cohort_result = await db.execute(
            select(ClinicalTrialCohort).where(
                ClinicalTrialCohort.id == cohort_id,
                ClinicalTrialCohort.trial_id == trial_id,
            )
        )
        cohort_row = cohort_result.scalar_one_or_none()
        if not cohort_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Cohort {cohort_id} not found in trial {trial_id}",
            )

        logger.info(
            "cohort_genomic_summary",
            cohort_id=str(cohort_id),
            trial_id=str(trial_id),
        )

        variant_frequencies: dict[str, float] = {}
        biomarker_distributions: dict[str, dict] = {}
        top_mutated: list[dict] = []
        actionable: list[GenomicBiomarkerResult] = []
        patient_count = cohort_row.cohort_size or 0

        if self.settings.clinical_trials_fhir_endpoint:
            fhir = self._get_fhir_client()
            try:
                patients = await fhir.search_patients(
                    cohort_row.criteria or {}
                )
                patient_count = len(patients) if patients else patient_count

                gene_mutation_counts: Counter = Counter()
                biomarker_values: defaultdict[str, list[float]] = defaultdict(list)

                for patient in patients:
                    for obs in patient.observations:
                        code = obs.get("code", "")
                        value = obs.get("value")
                        if code and value is not None:
                            try:
                                biomarker_values[code].append(float(value))
                            except (ValueError, TypeError):
                                pass

                    for ref in patient.genomic_data_refs:
                        if "DiagnosticReport" in ref:
                            gene_mutation_counts["unknown_gene"] += 1

                if patient_count > 0:
                    for gene, count in gene_mutation_counts.items():
                        variant_frequencies[gene] = round(
                            count / patient_count, 4
                        )

                for biomarker, values in biomarker_values.items():
                    if values:
                        biomarker_distributions[biomarker] = {
                            "mean": round(statistics.mean(values), 4),
                            "median": round(statistics.median(values), 4),
                            "std": round(
                                statistics.stdev(values) if len(values) > 1 else 0.0,
                                4,
                            ),
                            "min": round(min(values), 4),
                            "max": round(max(values), 4),
                            "n": len(values),
                        }

                top_mutated = [
                    {
                        "gene": gene,
                        "mutation_count": count,
                        "frequency": round(count / max(patient_count, 1), 4),
                    }
                    for gene, count in gene_mutation_counts.most_common(20)
                ]

            finally:
                await fhir.close()

        now = datetime.now(UTC)
        return CohortGenomicSummary(
            cohort_id=cohort_id,
            total_patients=patient_count,
            variant_frequencies=variant_frequencies,
            biomarker_distributions=biomarker_distributions,
            top_mutated_genes=top_mutated,
            actionable_variants=actionable,
            generated_at=now,
        )

    # ── 10. validate_cdisc ────────────────────────────────────────────

    async def validate_cdisc(
        self,
        org_id: uuid.UUID,
        trial_id: uuid.UUID,
        db: AsyncSession,
    ) -> CDISCValidationReport:
        """Run CDISC SDTM/ADaM validation across all relevant domains."""
        trial_result = await db.execute(
            select(ClinicalTrial).where(
                ClinicalTrial.id == trial_id,
                ClinicalTrial.org_id == org_id,
            )
        )
        trial_row = trial_result.scalar_one_or_none()
        if not trial_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Clinical trial {trial_id} not found",
            )

        logger.info("cdisc_validation_start", trial_id=str(trial_id))
        now = datetime.now(UTC)

        genomic_types = trial_row.genomic_data_types or []

        # Extract biomarker panel from JSONB
        bp_raw = trial_row.biomarker_panel
        has_biomarkers = False
        if isinstance(bp_raw, dict):
            has_biomarkers = bool(bp_raw.get("panel"))
        elif isinstance(bp_raw, list):
            has_biomarkers = bool(bp_raw)

        applicable_domains = [CDISCDomain.DM, CDISCDomain.AE, CDISCDomain.LB]

        if "WGS" in genomic_types or "WES" in genomic_types or "panel" in genomic_types:
            applicable_domains.append(CDISCDomain.GF)
        if has_biomarkers:
            applicable_domains.append(CDISCDomain.PF)
        if trial_row.indication and "tumor" in (trial_row.indication or "").lower():
            applicable_domains.extend([CDISCDomain.RS, CDISCDomain.TR, CDISCDomain.TU])

        results: list[CDISCValidationResult] = []
        total_errors = 0
        total_warnings = 0

        for domain in applicable_domains:
            domain_issues = self._validate_cdisc_domain(
                domain, trial_row, genomic_types, has_biomarkers
            )
            errors_in_domain = sum(
                1 for i in domain_issues if i.severity == "error"
            )
            warnings_in_domain = sum(
                1 for i in domain_issues if i.severity == "warning"
            )
            total_errors += errors_in_domain
            total_warnings += warnings_in_domain

            results.append(
                CDISCValidationResult(
                    dataset=f"{trial_row.trial_id}_{domain.value}",
                    domain=domain,
                    issues=domain_issues,
                    is_valid=errors_in_domain == 0,
                    total_records=trial_row.current_enrollment or 0,
                    validated_at=now,
                )
            )

        overall_valid = total_errors == 0

        logger.info(
            "cdisc_validation_complete",
            trial_id=str(trial_id),
            overall_valid=overall_valid,
            errors=total_errors,
            warnings=total_warnings,
        )

        return CDISCValidationReport(
            trial_id=trial_id,
            results=results,
            overall_valid=overall_valid,
            total_errors=total_errors,
            total_warnings=total_warnings,
            validated_at=now,
        )

    def _validate_cdisc_domain(
        self,
        domain: CDISCDomain,
        trial: ClinicalTrial,
        genomic_types: list[str],
        has_biomarkers: bool,
    ) -> list[CDISCIssue]:
        """Run domain-specific CDISC SDTM validation rules."""
        issues: list[CDISCIssue] = []

        if domain == CDISCDomain.DM:
            if not trial.indication:
                issues.append(
                    CDISCIssue(
                        rule_id="SD0001",
                        severity="warning",
                        message="INDICATION not populated; recommended for DM.DISEASE",
                        variable="DM.DISEASE",
                    )
                )
            if (trial.current_enrollment or 0) == 0:
                issues.append(
                    CDISCIssue(
                        rule_id="SD0002",
                        severity="warning",
                        message="No enrolled subjects; DM domain will be empty",
                        variable="DM.SUBJID",
                    )
                )

        elif domain == CDISCDomain.AE:
            if not trial.start_date:
                issues.append(
                    CDISCIssue(
                        rule_id="SD0010",
                        severity="warning",
                        message="Trial start date not set; AE.AESTDTC reference dates may be incomplete",
                        variable="AE.AESTDTC",
                    )
                )

        elif domain == CDISCDomain.LB:
            if not has_biomarkers:
                issues.append(
                    CDISCIssue(
                        rule_id="SD0020",
                        severity="info",
                        message="No biomarker panel defined; LB domain may lack genomic laboratory results",
                        variable="LB.LBTESTCD",
                    )
                )

        elif domain == CDISCDomain.GF:
            if not genomic_types:
                issues.append(
                    CDISCIssue(
                        rule_id="SD0030",
                        severity="error",
                        message="GF domain required but no genomic data types specified",
                        variable="GF.GFTEST",
                    )
                )
            else:
                valid_gf_methods = {"WGS", "WES", "panel", "RNA-seq"}
                for gt in genomic_types:
                    if gt not in valid_gf_methods:
                        issues.append(
                            CDISCIssue(
                                rule_id="SD0031",
                                severity="warning",
                                message=f"Genomic data type '{gt}' may not map to standard GF.GFMETHOD values",
                                variable="GF.GFMETHOD",
                            )
                        )

        elif domain == CDISCDomain.PF:
            if not has_biomarkers:
                issues.append(
                    CDISCIssue(
                        rule_id="SD0040",
                        severity="error",
                        message="PF domain required but no biomarker panel defined",
                        variable="PF.PFTEST",
                    )
                )

        elif domain in (CDISCDomain.RS, CDISCDomain.TR, CDISCDomain.TU):
            if not trial.indication or "tumor" not in (trial.indication or "").lower():
                issues.append(
                    CDISCIssue(
                        rule_id="SD0050",
                        severity="warning",
                        message=f"{domain.value} domain included but indication may not be oncology",
                        variable=f"{domain.value}.DOMAIN",
                    )
                )

        return issues

    # ── 11. get_biomarker_analysis ────────────────────────────────────

    async def get_biomarker_analysis(
        self,
        org_id: uuid.UUID,
        trial_id: uuid.UUID,
        db: AsyncSession,
    ) -> BiomarkerAnalysisResult:
        """Compute biomarker distribution analysis across all cohorts."""
        trial_result = await db.execute(
            select(ClinicalTrial).where(
                ClinicalTrial.id == trial_id,
                ClinicalTrial.org_id == org_id,
            )
        )
        trial_row = trial_result.scalar_one_or_none()
        if not trial_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Clinical trial {trial_id} not found",
            )

        cohort_result = await db.execute(
            select(ClinicalTrialCohort).where(
                ClinicalTrialCohort.trial_id == trial_id,
            )
        )
        cohorts = cohort_result.scalars().all()

        logger.info(
            "biomarker_analysis_start",
            trial_id=str(trial_id),
            cohort_count=len(cohorts),
        )

        now = datetime.now(UTC)
        total_patients = sum(c.cohort_size or 0 for c in cohorts)
        biomarker_summaries: dict[str, dict] = {}
        stratification_by_arm: dict[str, dict] = {}
        correlation_matrix: dict[str, dict[str, float]] = {}

        # Extract biomarker panel from JSONB
        bp_raw = trial_row.biomarker_panel
        if isinstance(bp_raw, dict):
            biomarker_panel = bp_raw.get("panel", [])
        elif isinstance(bp_raw, list):
            biomarker_panel = bp_raw
        else:
            biomarker_panel = []

        for biomarker in biomarker_panel:
            biomarker_summaries[biomarker] = {
                "defined_in_panel": True,
                "total_patients": total_patients,
                "measured_count": 0,
            }

        for cohort in cohorts:
            arm_name = f"{cohort.name} ({cohort.arm_type})"
            arm_data: dict[str, Any] = {
                "patient_count": cohort.cohort_size or 0,
                "biomarker_criteria": cohort.biomarker_criteria or {},
            }
            stratification_by_arm[arm_name] = arm_data

        for i, bm1 in enumerate(biomarker_panel):
            correlation_matrix[bm1] = {}
            for j, bm2 in enumerate(biomarker_panel):
                correlation_matrix[bm1][bm2] = 1.0 if i == j else 0.0

        return BiomarkerAnalysisResult(
            trial_id=trial_id,
            total_patients=total_patients,
            biomarker_summaries=biomarker_summaries,
            stratification_by_arm=stratification_by_arm,
            correlation_matrix=correlation_matrix,
            generated_at=now,
        )

    # ── 12. link_genomic_analysis ─────────────────────────────────────

    async def link_genomic_analysis(
        self,
        org_id: uuid.UUID,
        trial_id: uuid.UUID,
        analysis_id: uuid.UUID,
        db: AsyncSession,
    ) -> TrialResponse:
        """Link a computational genomic analysis to this trial."""
        result = await db.execute(
            select(ClinicalTrial).where(
                ClinicalTrial.id == trial_id,
                ClinicalTrial.org_id == org_id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Clinical trial {trial_id} not found",
            )

        data_sources = dict(row.data_sources or {})
        current_links: list[str] = [
            str(a) for a in data_sources.get("linked_analyses", [])
        ]
        if str(analysis_id) in current_links:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Analysis {analysis_id} is already linked to this trial",
            )

        current_links.append(str(analysis_id))
        data_sources["linked_analyses"] = current_links
        row.data_sources = data_sources
        await db.flush()

        logger.info(
            "analysis_linked_to_trial",
            trial_id=str(trial_id),
            analysis_id=str(analysis_id),
        )
        return self._trial_to_response(row)
