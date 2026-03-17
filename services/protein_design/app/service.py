"""Protein design service business logic."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import ProteinDesignJob

from .config import ProteinDesignSettings
from .schemas import (
    CandidateSequence,
    DesignListResponse,
    DesignRequest,
    DesignResponse,
    DesignType,
    OptimizeRequest,
    SelectCandidatesRequest,
    ValidationCheck,
    ValidationResponse,
    ValidationResult,
)

log = structlog.get_logger()


class ProteinDesignService:
    """Manages ESM-3 protein design jobs, validation, and candidate selection."""

    def __init__(self, settings: ProteinDesignSettings) -> None:
        self.settings = settings

    # ── Helper: DB row -> response ─────────────────────────────────

    @staticmethod
    def _row_to_response(row: ProteinDesignJob) -> DesignResponse:
        """Convert a DB model to a Pydantic response."""
        candidates = [
            CandidateSequence(**c)
            for c in (row.generated_sequences or [])
        ]

        return DesignResponse(
            id=row.id,
            org_id=row.org_id,
            project_id=row.project_id,
            design_type=row.design_type,
            template_sequence=row.template_sequence,
            num_candidates=row.num_candidates,
            candidates=candidates,
            status=row.status,
            error_message=row.error_message,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    # ── Generate novel sequences ───────────────────────────────────

    async def generate_sequences(
        self,
        request: DesignRequest,
        db: AsyncSession,
    ) -> DesignResponse:
        """Generate novel protein sequences using ESM-3 via the MCP server.

        Creates a DB record, sends the design request to the protein design
        MCP server, and stores the generated candidates.
        """
        log.info(
            "protein_design_generate_start",
            design_type=request.design_type.value,
            num_candidates=request.num_candidates,
            has_template=request.template_sequence is not None,
        )

        job = ProteinDesignJob(
            org_id=request.org_id,
            project_id=request.project_id,
            design_type=request.design_type.value,
            template_sequence=request.template_sequence,
            design_constraints={
                "constraints": [c.model_dump() for c in request.constraints]
            } if request.constraints else None,
            target_properties={
                "targets": [t.model_dump() for t in request.target_properties]
            } if request.target_properties else None,
            model="esm3",
            num_candidates=request.num_candidates,
            status="running",
        )
        db.add(job)
        await db.flush()

        mcp_url = self.settings.protein_design_mcp_url
        candidates: list[CandidateSequence] = []

        try:
            async with httpx.AsyncClient(timeout=600.0) as client:
                payload: dict[str, Any] = {
                    "design_type": request.design_type.value,
                    "num_candidates": request.num_candidates,
                    "temperature": request.temperature,
                }
                if request.template_sequence:
                    payload["template_sequence"] = request.template_sequence
                if request.sequence_length:
                    payload["sequence_length"] = request.sequence_length
                if request.constraints:
                    payload["constraints"] = [c.model_dump() for c in request.constraints]
                if request.target_properties:
                    payload["target_properties"] = [t.model_dump() for t in request.target_properties]

                resp = await client.post(
                    f"{mcp_url}/tools/generate_protein_sequences",
                    json=payload,
                )
                resp.raise_for_status()
                result = resp.json().get("result", {})

            candidates = [
                CandidateSequence(
                    index=cs.get("index", i),
                    sequence=cs["sequence"],
                    log_likelihood=cs.get("log_likelihood", 0.0),
                    perplexity=cs.get("perplexity", 0.0),
                    identity_to_template=cs.get("identity_to_template"),
                    predicted_plddt=cs.get("predicted_plddt"),
                    property_scores=cs.get("property_scores", {}),
                    constraint_satisfaction=cs.get("constraint_satisfaction", 1.0),
                )
                for i, cs in enumerate(result.get("candidates", []))
            ]

            job.generated_sequences = [c.model_dump() for c in candidates]
            job.quality_scores = result.get("quality_scores", {})
            job.status = "complete"

        except httpx.HTTPError as exc:
            log.error("protein_design_generate_error", job_id=str(job.id), error=str(exc))
            job.status = "error"
            job.error_message = f"Protein design generation failed: {exc}"

        await db.flush()

        return DesignResponse(
            id=job.id,
            org_id=job.org_id,
            project_id=job.project_id,
            design_type=request.design_type,
            template_sequence=request.template_sequence,
            num_candidates=request.num_candidates,
            candidates=candidates,
            status=job.status,
            error_message=job.error_message,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    # ── Optimize existing sequence ─────────────────────────────────

    async def optimize_sequence(
        self,
        request: OptimizeRequest,
        db: AsyncSession,
    ) -> DesignResponse:
        """Optimize an existing protein sequence using ESM-3.

        Generates variants with improved target properties while respecting
        fixed positions and maximum mutation constraints.
        """
        log.info(
            "protein_design_optimize_start",
            sequence_length=len(request.sequence),
            num_targets=len(request.optimization_targets),
            max_mutations=request.max_mutations,
        )

        job = ProteinDesignJob(
            org_id=request.org_id,
            project_id=request.project_id,
            design_type=DesignType.SEQUENCE_OPTIMIZATION.value,
            template_sequence=request.sequence,
            target_properties={
                "targets": [t.model_dump() for t in request.optimization_targets],
                "fixed_positions": request.fixed_positions,
                "max_mutations": request.max_mutations,
            },
            model="esm3",
            num_candidates=request.num_candidates,
            status="running",
        )
        db.add(job)
        await db.flush()

        mcp_url = self.settings.protein_design_mcp_url
        candidates: list[CandidateSequence] = []

        try:
            async with httpx.AsyncClient(timeout=600.0) as client:
                payload = {
                    "sequence": request.sequence,
                    "optimization_targets": [t.model_dump() for t in request.optimization_targets],
                    "fixed_positions": request.fixed_positions,
                    "max_mutations": request.max_mutations,
                    "num_candidates": request.num_candidates,
                }
                resp = await client.post(
                    f"{mcp_url}/tools/optimize_sequence",
                    json=payload,
                )
                resp.raise_for_status()
                result = resp.json().get("result", {})

            candidates = [
                CandidateSequence(
                    index=cs.get("index", i),
                    sequence=cs["sequence"],
                    log_likelihood=cs.get("log_likelihood", 0.0),
                    perplexity=cs.get("perplexity", 0.0),
                    identity_to_template=cs.get("identity_to_template"),
                    predicted_plddt=cs.get("predicted_plddt"),
                    property_scores=cs.get("property_scores", {}),
                    constraint_satisfaction=cs.get("constraint_satisfaction", 1.0),
                )
                for i, cs in enumerate(result.get("candidates", []))
            ]

            job.generated_sequences = [c.model_dump() for c in candidates]
            job.quality_scores = result.get("quality_scores", {})
            job.status = "complete"

        except httpx.HTTPError as exc:
            log.error("protein_design_optimize_error", job_id=str(job.id), error=str(exc))
            job.status = "error"
            job.error_message = f"Protein design optimization failed: {exc}"

        await db.flush()

        return DesignResponse(
            id=job.id,
            org_id=job.org_id,
            project_id=job.project_id,
            design_type=DesignType.SEQUENCE_OPTIMIZATION,
            template_sequence=request.sequence,
            num_candidates=request.num_candidates,
            candidates=candidates,
            status=job.status,
            error_message=job.error_message,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    # ── Retrieve job ───────────────────────────────────────────────

    async def get_job(
        self,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> DesignResponse:
        """Retrieve a protein design job by ID."""
        result = await db.execute(
            select(ProteinDesignJob).where(ProteinDesignJob.id == job_id)
        )
        row = result.scalar_one()
        return self._row_to_response(row)

    # ── List jobs ──────────────────────────────────────────────────

    async def list_jobs(
        self,
        project_id: uuid.UUID,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 20,
    ) -> DesignListResponse:
        """List protein design jobs for a project with pagination."""
        offset = (page - 1) * page_size

        count_result = await db.execute(
            select(func.count()).select_from(ProteinDesignJob).where(
                ProteinDesignJob.project_id == project_id
            )
        )
        total = count_result.scalar_one()

        result = await db.execute(
            select(ProteinDesignJob)
            .where(ProteinDesignJob.project_id == project_id)
            .order_by(ProteinDesignJob.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        rows = result.scalars().all()

        return DesignListResponse(
            items=[self._row_to_response(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    # ── Validate candidates ────────────────────────────────────────

    async def validate_candidates(
        self,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> ValidationResponse:
        """Validate design candidates for structural viability and properties.

        Runs each candidate through structure prediction quality checks,
        solubility prediction, stability assessment, aggregation propensity,
        and immunogenicity scoring via the protein design MCP server.
        """
        result = await db.execute(
            select(ProteinDesignJob).where(ProteinDesignJob.id == job_id)
        )
        row = result.scalar_one()

        candidates = row.generated_sequences or []
        if not candidates:
            return ValidationResponse(
                job_id=job_id,
                status="complete",
                num_passed=0,
                num_failed=0,
            )

        mcp_url = self.settings.protein_design_mcp_url
        validation_results: list[ValidationResult] = []

        try:
            async with httpx.AsyncClient(timeout=600.0) as client:
                for candidate in candidates:
                    payload = {
                        "sequence": candidate["sequence"],
                        "check_structure": True,
                        "check_solubility": True,
                        "check_stability": True,
                        "check_aggregation": True,
                        "check_immunogenicity": True,
                    }
                    resp = await client.post(
                        f"{mcp_url}/tools/validate_designed_sequence",
                        json=payload,
                    )
                    resp.raise_for_status()
                    vr = resp.json().get("result", {})

                    checks = [
                        ValidationCheck(
                            check_name=ck["check_name"],
                            passed=ck["passed"],
                            score=ck.get("score", 0.0),
                            details=ck.get("details", ""),
                            threshold=ck.get("threshold"),
                        )
                        for ck in vr.get("checks", [])
                    ]

                    overall_pass = all(ck.passed for ck in checks)

                    validation_results.append(ValidationResult(
                        candidate_index=candidate.get("index", 0),
                        sequence=candidate["sequence"],
                        overall_pass=overall_pass,
                        checks=checks,
                        predicted_structure_plddt=vr.get("predicted_structure_plddt"),
                        predicted_solubility=vr.get("predicted_solubility"),
                        predicted_stability_ddg=vr.get("predicted_stability_ddg"),
                        aggregation_propensity=vr.get("aggregation_propensity"),
                        immunogenicity_score=vr.get("immunogenicity_score"),
                    ))

            num_passed = sum(1 for vr in validation_results if vr.overall_pass)
            num_failed = len(validation_results) - num_passed

            # Store validation results in DB
            row.validation_results = {
                "results": [vr.model_dump() for vr in validation_results],
                "num_passed": num_passed,
                "num_failed": num_failed,
            }
            await db.flush()

            return ValidationResponse(
                job_id=job_id,
                validation_results=validation_results,
                num_passed=num_passed,
                num_failed=num_failed,
                status="complete",
            )

        except httpx.HTTPError as exc:
            log.error("protein_design_validate_error", job_id=str(job_id), error=str(exc))
            return ValidationResponse(
                job_id=job_id,
                status="error",
                error_message=f"Validation failed: {exc}",
            )

    # ── Select candidates ──────────────────────────────────────────

    async def select_candidates(
        self,
        job_id: uuid.UUID,
        request: SelectCandidatesRequest,
        db: AsyncSession,
    ) -> DesignResponse:
        """Mark specific candidates as selected for downstream use.

        Updates the design job record to flag selected candidates and
        stores the selection rationale.
        """
        result = await db.execute(
            select(ProteinDesignJob).where(ProteinDesignJob.id == job_id)
        )
        row = result.scalar_one()

        candidates = row.generated_sequences or []
        selected_indices = set(request.candidate_indices)

        updated_candidates = []
        selected_seqs = []
        for c in candidates:
            c_copy = dict(c)
            if c_copy.get("index") in selected_indices:
                c_copy["selected"] = True
                selected_seqs.append(c_copy["sequence"])
            else:
                c_copy["selected"] = False
            updated_candidates.append(c_copy)

        row.generated_sequences = updated_candidates
        row.selected_candidates = [
            {"index": idx, "sequence": seq, "notes": request.notes}
            for idx, seq in zip(sorted(selected_indices), selected_seqs)
        ]

        await db.flush()

        log.info(
            "protein_design_select",
            job_id=str(job_id),
            num_selected=len(selected_indices),
        )

        return self._row_to_response(row)
