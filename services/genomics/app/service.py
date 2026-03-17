"""Genomics service business logic."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import ComparativeGenomicsJob, MultiOmicsIntegration

from .config import GenomicsSettings
from .schemas import (
    ComparativeGenomicsRequest,
    ComparativeGenomicsResponse,
    EnrichmentResult,
    Evo2AnalysisRequest,
    Evo2AnalysisResponse,
    Evo2GenerationRequest,
    Evo2GenerationResponse,
    GeneratedSequence,
    KeyFinding,
    MultiOmicsDataset,
    MultiOmicsRequest,
    MultiOmicsResponse,
    OrthologGroup,
    RegulatoryElement,
    SyntenyBlock,
    VariantEffect,
)

log = structlog.get_logger()


class GenomicsService:
    """Manages genomic analysis, DNA generation, and comparative genomics."""

    def __init__(self, settings: GenomicsSettings) -> None:
        self.settings = settings

    # ── Evo 2 Analysis ─────────────────────────────────────────────

    async def analyze_sequence(
        self,
        request: Evo2AnalysisRequest,
    ) -> Evo2AnalysisResponse:
        """Run Evo 2 genomic sequence analysis via the genomics MCP server.

        Dispatches the analysis request to the Evo 2 MCP tool and parses
        the response into structured variant effects, regulatory elements,
        gene function scores, and conservation data.
        """
        job_id = uuid.uuid4()
        log.info(
            "evo2_analysis_start",
            job_id=str(job_id),
            analysis_type=request.analysis_type.value,
            sequence_length=len(request.sequence),
        )

        mcp_url = self.settings.genomics_mcp_url
        now = datetime.now(UTC)

        try:
            async with httpx.AsyncClient(timeout=self.settings.alignment_timeout_seconds) as client:
                payload = {
                    "sequence": request.sequence,
                    "analysis_type": request.analysis_type.value,
                    "context_window": request.context_window,
                    "species": request.species,
                }
                if request.variants:
                    payload["variants"] = [v.model_dump() for v in request.variants]

                resp = await client.post(
                    f"{mcp_url}/tools/analyze_genomic_sequence",
                    json=payload,
                )
                resp.raise_for_status()
                result = resp.json().get("result", {})

            variant_effects = [
                VariantEffect(
                    variant=ve["variant"],
                    log_likelihood_ratio=ve.get("log_likelihood_ratio", 0.0),
                    effect_category=ve.get("effect_category", "uncertain"),
                    functional_impact=ve.get("functional_impact", ""),
                    confidence=ve.get("confidence", 0.0),
                )
                for ve in result.get("variant_effects", [])
            ]

            regulatory_elements = [
                RegulatoryElement(
                    start=re["start"],
                    end=re["end"],
                    element_type=re.get("element_type", "unknown"),
                    score=re.get("score", 0.0),
                    strand=re.get("strand", "+"),
                )
                for re in result.get("regulatory_elements", [])
            ]

            return Evo2AnalysisResponse(
                job_id=job_id,
                org_id=request.org_id,
                project_id=request.project_id,
                analysis_type=request.analysis_type,
                sequence_length=len(request.sequence),
                species=request.species,
                variant_effects=variant_effects,
                regulatory_elements=regulatory_elements,
                gene_function_scores=result.get("gene_function_scores", {}),
                conservation_scores=result.get("conservation_scores", []),
                summary=result.get("summary", ""),
                status="complete",
                created_at=now,
                updated_at=now,
            )

        except httpx.HTTPError as exc:
            log.error("evo2_analysis_error", job_id=str(job_id), error=str(exc))
            return Evo2AnalysisResponse(
                job_id=job_id,
                org_id=request.org_id,
                project_id=request.project_id,
                analysis_type=request.analysis_type,
                sequence_length=len(request.sequence),
                species=request.species,
                status="error",
                error_message=f"Evo 2 analysis failed: {exc}",
                created_at=now,
                updated_at=now,
            )

    # ── Evo 2 DNA Generation ───────────────────────────────────────

    async def generate_dna(
        self,
        request: Evo2GenerationRequest,
    ) -> Evo2GenerationResponse:
        """Generate DNA sequences using Evo 2 via the genomics MCP server.

        Supports unconditional generation, conditional generation with a
        prompt sequence, infilling masked positions, and variant scanning.
        """
        job_id = uuid.uuid4()
        log.info(
            "evo2_generation_start",
            job_id=str(job_id),
            strategy=request.strategy.value,
            generation_length=request.generation_length,
            num_sequences=request.num_sequences,
        )

        mcp_url = self.settings.genomics_mcp_url
        now = datetime.now(UTC)

        try:
            async with httpx.AsyncClient(timeout=self.settings.alignment_timeout_seconds) as client:
                payload: dict[str, Any] = {
                    "strategy": request.strategy.value,
                    "generation_length": request.generation_length,
                    "num_sequences": request.num_sequences,
                    "temperature": request.temperature,
                    "top_k": request.top_k,
                }
                if request.prompt_sequence:
                    payload["prompt_sequence"] = request.prompt_sequence
                if request.mask_positions:
                    payload["mask_positions"] = request.mask_positions
                if request.target_gc_content is not None:
                    payload["target_gc_content"] = request.target_gc_content

                resp = await client.post(
                    f"{mcp_url}/tools/generate_dna_sequence",
                    json=payload,
                )
                resp.raise_for_status()
                result = resp.json().get("result", {})

            generated = [
                GeneratedSequence(
                    index=gs.get("index", i),
                    sequence=gs["sequence"],
                    log_likelihood=gs.get("log_likelihood", 0.0),
                    gc_content=gs.get("gc_content", _compute_gc_content(gs["sequence"])),
                    repeat_fraction=gs.get("repeat_fraction", 0.0),
                    quality_score=gs.get("quality_score", 0.0),
                )
                for i, gs in enumerate(result.get("generated_sequences", []))
            ]

            return Evo2GenerationResponse(
                job_id=job_id,
                org_id=request.org_id,
                project_id=request.project_id,
                strategy=request.strategy,
                generated_sequences=generated,
                generation_length=request.generation_length,
                num_requested=request.num_sequences,
                prompt_length=len(request.prompt_sequence) if request.prompt_sequence else None,
                status="complete",
                created_at=now,
                updated_at=now,
            )

        except httpx.HTTPError as exc:
            log.error("evo2_generation_error", job_id=str(job_id), error=str(exc))
            return Evo2GenerationResponse(
                job_id=job_id,
                org_id=request.org_id,
                project_id=request.project_id,
                strategy=request.strategy,
                generation_length=request.generation_length,
                num_requested=request.num_sequences,
                status="error",
                error_message=f"Evo 2 generation failed: {exc}",
                created_at=now,
                updated_at=now,
            )

    # ── Comparative Genomics ───────────────────────────────────────

    async def submit_comparative_analysis(
        self,
        request: ComparativeGenomicsRequest,
        db: AsyncSession,
    ) -> ComparativeGenomicsResponse:
        """Submit a comparative genomics analysis job.

        Creates a DB record and dispatches the analysis to the genomics MCP
        server. For long-running analyses, the job runs asynchronously and
        the client polls via get_comparative_job.
        """
        log.info(
            "comparative_genomics_start",
            reference=request.reference_genome,
            num_queries=len(request.query_genomes),
            analysis_type=request.analysis_type.value,
        )

        job = ComparativeGenomicsJob(
            org_id=request.org_id,
            project_id=request.project_id,
            analysis_type=request.analysis_type.value,
            reference_genome=request.reference_genome,
            query_genomes=request.query_genomes,
            parameters=request.parameters,
            status="running",
        )
        db.add(job)
        await db.flush()

        mcp_url = self.settings.genomics_mcp_url

        try:
            async with httpx.AsyncClient(timeout=self.settings.alignment_timeout_seconds) as client:
                # Step 1: Genome alignment
                align_payload = {
                    "reference_genome": request.reference_genome,
                    "query_genomes": request.query_genomes,
                    "analysis_type": request.analysis_type.value,
                    "parameters": request.parameters,
                }
                if request.regions_of_interest:
                    align_payload["regions_of_interest"] = request.regions_of_interest

                align_resp = await client.post(
                    f"{mcp_url}/tools/align_genomes",
                    json=align_payload,
                )
                align_resp.raise_for_status()
                align_result = align_resp.json().get("result", {})

                # Step 2: Ortholog detection (if applicable)
                ortholog_groups: list[OrthologGroup] = []
                if request.analysis_type.value in ("ortholog_detection", "phylogenetics"):
                    ortho_resp = await client.post(
                        f"{mcp_url}/tools/find_ortholog_groups",
                        json={
                            "reference_genome": request.reference_genome,
                            "query_genomes": request.query_genomes,
                            "alignment_data": align_result.get("alignment_summary", {}),
                        },
                    )
                    ortho_resp.raise_for_status()
                    ortho_result = ortho_resp.json().get("result", {})
                    ortholog_groups = [
                        OrthologGroup(
                            group_id=og["group_id"],
                            gene_ids=og["gene_ids"],
                            gene_names=og.get("gene_names", {}),
                            identity_matrix=og.get("identity_matrix", {}),
                            conservation_score=og.get("conservation_score", 0.0),
                        )
                        for og in ortho_result.get("ortholog_groups", [])
                    ]

            synteny_blocks = [
                SyntenyBlock(
                    reference_chr=sb["reference_chr"],
                    reference_start=sb["reference_start"],
                    reference_end=sb["reference_end"],
                    query_genome=sb["query_genome"],
                    query_chr=sb["query_chr"],
                    query_start=sb["query_start"],
                    query_end=sb["query_end"],
                    orientation=sb.get("orientation", "+"),
                    identity_pct=sb.get("identity_pct", 0.0),
                )
                for sb in align_result.get("synteny_blocks", [])
            ]

            conserved = align_result.get("conserved_regions", [])
            divergent = align_result.get("divergent_regions", [])
            phylo_tree = align_result.get("phylogenetic_tree")
            summary = align_result.get("summary", "")

            job.alignment_results = align_result.get("alignment_summary", {})
            job.synteny_blocks = [sb.model_dump() for sb in synteny_blocks]
            job.conserved_regions = conserved
            job.divergent_regions = divergent
            job.phylogenetic_tree = phylo_tree
            job.summary = summary
            job.status = "complete"

        except httpx.HTTPError as exc:
            log.error("comparative_genomics_error", job_id=str(job.id), error=str(exc))
            job.status = "error"
            job.error_message = f"Comparative genomics analysis failed: {exc}"
            synteny_blocks = []
            ortholog_groups = []
            conserved = []
            divergent = []
            phylo_tree = None
            summary = ""

        await db.flush()

        return ComparativeGenomicsResponse(
            job_id=job.id,
            org_id=job.org_id,
            project_id=job.project_id,
            reference_genome=job.reference_genome,
            query_genomes=job.query_genomes,
            analysis_type=request.analysis_type,
            synteny_blocks=synteny_blocks,
            ortholog_groups=ortholog_groups,
            conserved_regions=conserved,
            divergent_regions=divergent,
            phylogenetic_tree=phylo_tree,
            summary=summary,
            status=job.status,
            error_message=job.error_message,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    async def get_comparative_job(
        self,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> ComparativeGenomicsResponse:
        """Retrieve a comparative genomics job by ID."""
        result = await db.execute(
            select(ComparativeGenomicsJob).where(ComparativeGenomicsJob.id == job_id)
        )
        row = result.scalar_one()

        synteny_blocks = [
            SyntenyBlock(**sb)
            for sb in (row.synteny_blocks or [])
        ]

        return ComparativeGenomicsResponse(
            job_id=row.id,
            org_id=row.org_id,
            project_id=row.project_id,
            reference_genome=row.reference_genome,
            query_genomes=row.query_genomes,
            analysis_type=row.analysis_type,
            synteny_blocks=synteny_blocks,
            conserved_regions=row.conserved_regions or [],
            divergent_regions=row.divergent_regions or [],
            phylogenetic_tree=row.phylogenetic_tree,
            summary=row.summary or "",
            status=row.status,
            error_message=row.error_message,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    # ── Multi-Omics Integration ────────────────────────────────────

    async def submit_multi_omics(
        self,
        request: MultiOmicsRequest,
        db: AsyncSession,
    ) -> MultiOmicsResponse:
        """Submit a multi-omics integration analysis.

        Creates a DB record and orchestrates the integration by fetching
        dataset metadata, running correlation analysis, enrichment, and
        pathway overlap detection via MCP tools.
        """
        log.info(
            "multi_omics_start",
            num_datasets=len(request.datasets),
            method=request.integration_method.value,
        )

        omics_types = [ds.omics_type.value for ds in request.datasets]
        dataset_ids = [ds.dataset_id for ds in request.datasets]

        job = MultiOmicsIntegration(
            org_id=request.org_id,
            project_id=request.project_id,
            dataset_ids=dataset_ids,
            omics_types=omics_types,
            integration_method=request.integration_method.value,
            parameters=request.parameters,
            status="running",
        )
        db.add(job)
        await db.flush()

        mcp_url = self.settings.genomics_mcp_url
        enrichment_results: list[EnrichmentResult] = []
        key_findings: list[KeyFinding] = []
        correlation_matrix: dict | None = None
        pathway_overlaps: dict | None = None
        visualization_data: dict | None = None
        summary = ""

        try:
            async with httpx.AsyncClient(timeout=self.settings.alignment_timeout_seconds) as client:
                # Run integration via the genomics MCP server
                integration_payload: dict[str, Any] = {
                    "dataset_ids": [str(d) for d in dataset_ids],
                    "omics_types": omics_types,
                    "integration_method": request.integration_method.value,
                    "parameters": request.parameters,
                }
                if request.target_genes:
                    integration_payload["target_genes"] = request.target_genes

                resp = await client.post(
                    f"{mcp_url}/tools/analyze_genomic_sequence",
                    json={
                        "sequence": "",
                        "analysis_type": "multi_omics",
                        "multi_omics_params": integration_payload,
                    },
                )
                resp.raise_for_status()
                result = resp.json().get("result", {})

                correlation_matrix = result.get("correlation_matrix")
                pathway_overlaps = result.get("pathway_overlaps")
                visualization_data = result.get("visualization_data")
                summary = result.get("summary", "")

                enrichment_results = [
                    EnrichmentResult(
                        term=er["term"],
                        source=er.get("source", "unknown"),
                        p_value=er["p_value"],
                        adjusted_p_value=er.get("adjusted_p_value", er["p_value"]),
                        overlap_genes=er.get("overlap_genes", []),
                        overlap_ratio=er.get("overlap_ratio", 0.0),
                    )
                    for er in result.get("enrichment_results", [])
                ]

                key_findings = [
                    KeyFinding(
                        finding_type=kf["finding_type"],
                        description=kf["description"],
                        evidence_score=kf.get("evidence_score", 0.0),
                        involved_genes=kf.get("involved_genes", []),
                        omics_types=kf.get("omics_types", []),
                    )
                    for kf in result.get("key_findings", [])
                ]

            job.correlation_matrix = correlation_matrix
            job.enrichment_results = {
                "results": [er.model_dump() for er in enrichment_results]
            }
            job.pathway_overlaps = pathway_overlaps
            job.key_findings = [kf.model_dump() for kf in key_findings]
            job.visualization_data = visualization_data
            job.summary = summary
            job.status = "complete"

        except httpx.HTTPError as exc:
            log.error("multi_omics_error", job_id=str(job.id), error=str(exc))
            job.status = "error"

        await db.flush()

        datasets = [
            MultiOmicsDataset(
                dataset_id=ds.dataset_id,
                omics_type=ds.omics_type,
                label=ds.label,
            )
            for ds in request.datasets
        ]

        return MultiOmicsResponse(
            job_id=job.id,
            org_id=job.org_id,
            project_id=job.project_id,
            datasets=datasets,
            integration_method=request.integration_method,
            correlation_matrix=correlation_matrix,
            enrichment_results=enrichment_results,
            pathway_overlaps=pathway_overlaps,
            key_findings=key_findings,
            visualization_data=visualization_data,
            summary=summary,
            status=job.status,
            error_message=getattr(job, "error_message", None),
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    async def get_multi_omics_job(
        self,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> MultiOmicsResponse:
        """Retrieve a multi-omics integration job by ID."""
        result = await db.execute(
            select(MultiOmicsIntegration).where(MultiOmicsIntegration.id == job_id)
        )
        row = result.scalar_one()

        enrichment_results = [
            EnrichmentResult(**er)
            for er in (row.enrichment_results or {}).get("results", [])
        ]
        key_findings_data = row.key_findings or []
        key_findings = [
            KeyFinding(**kf) for kf in key_findings_data
        ]

        datasets = [
            MultiOmicsDataset(
                dataset_id=did,
                omics_type=ot,
                label="",
            )
            for did, ot in zip(row.dataset_ids, row.omics_types)
        ]

        return MultiOmicsResponse(
            job_id=row.id,
            org_id=row.org_id,
            project_id=row.project_id,
            datasets=datasets,
            integration_method=row.integration_method,
            correlation_matrix=row.correlation_matrix,
            enrichment_results=enrichment_results,
            pathway_overlaps=row.pathway_overlaps,
            key_findings=key_findings,
            visualization_data=row.visualization_data,
            summary=row.summary or "",
            status=row.status,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )


def _compute_gc_content(sequence: str) -> float:
    """Compute GC content of a DNA sequence."""
    if not sequence:
        return 0.0
    seq_upper = sequence.upper()
    gc_count = seq_upper.count("G") + seq_upper.count("C")
    return round(gc_count / len(seq_upper), 4)
