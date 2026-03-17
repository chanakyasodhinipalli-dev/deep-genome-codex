"""Pathway service business logic."""

from __future__ import annotations

import time
import uuid
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import PathwayAnalysis

from .config import PathwaySettings
from .schemas import (
    DrugInfo,
    DrugTargetRequest,
    DrugTargetResponse,
    EnrichedPathway,
    EnrichmentRequest,
    EnrichmentResponse,
    GeneTarget,
    InteractionRequest,
    InteractionResponse,
    PathwayAnalysisCreateRequest,
    PathwayAnalysisListResponse,
    PathwayAnalysisResponse,
    PathwayDetail,
    PathwayGene,
    PathwayReaction,
    ProteinInteraction,
)


class PathwayService:
    """Routes pathway analysis requests to MCP servers and external APIs."""

    def __init__(self, settings: PathwaySettings) -> None:
        self.settings = settings

    async def _call_mcp_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call an MCP tool through the MCP gateway service."""
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{self.settings.mcp_gateway_url}/api/v1/mcp/tools/{tool_name}/call",
                json={"arguments": arguments},
            )
            resp.raise_for_status()
            return resp.json()

    # ── Enrichment ──────────────────────────────────────────────────

    async def enrichment_analysis(self, request: EnrichmentRequest) -> EnrichmentResponse:
        """Perform pathway enrichment analysis for a gene list.

        Queries KEGG and Reactome via MCP servers and applies multiple
        testing correction to the results.
        """
        start = time.monotonic()

        all_pathways: list[EnrichedPathway] = []
        unmapped_genes: list[str] = []

        for db in request.databases:
            try:
                result = await self._call_mcp_tool(
                    f"pathway_enrichment_{db}",
                    {
                        "gene_list": request.gene_list,
                        "organism": request.organism,
                        "pvalue_threshold": request.pvalue_threshold,
                    },
                )

                for pw in result.get("pathways", []):
                    all_pathways.append(
                        EnrichedPathway(
                            pathway_id=pw["pathway_id"],
                            pathway_name=pw["pathway_name"],
                            database=db,
                            gene_count=pw["gene_count"],
                            total_genes=pw["total_genes"],
                            pvalue=pw["pvalue"],
                            adjusted_pvalue=pw.get("adjusted_pvalue", pw["pvalue"]),
                            fold_enrichment=pw.get("fold_enrichment", 1.0),
                            overlapping_genes=pw.get("overlapping_genes", []),
                            description=pw.get("description"),
                        )
                    )

                unmapped_genes.extend(result.get("unmapped_genes", []))
            except httpx.HTTPError:
                # If an MCP server is unavailable, continue with other databases
                continue

        # Apply multiple testing correction
        all_pathways = self._apply_correction(all_pathways, request.correction_method)

        # Filter by adjusted p-value threshold
        significant = [
            p for p in all_pathways if p.adjusted_pvalue <= request.pvalue_threshold
        ]
        significant.sort(key=lambda p: p.adjusted_pvalue)

        elapsed = (time.monotonic() - start) * 1000
        unique_unmapped = list(set(unmapped_genes))

        return EnrichmentResponse(
            total_input_genes=len(request.gene_list),
            mapped_genes=len(request.gene_list) - len(unique_unmapped),
            unmapped_genes=unique_unmapped,
            enriched_pathways=significant,
            organism=request.organism,
            databases_searched=request.databases,
            analysis_time_ms=round(elapsed, 2),
        )

    @staticmethod
    def _apply_correction(
        pathways: list[EnrichedPathway], method: str
    ) -> list[EnrichedPathway]:
        """Apply multiple testing correction to p-values."""
        if not pathways:
            return pathways

        n = len(pathways)
        sorted_pathways = sorted(pathways, key=lambda p: p.pvalue)

        if method == "bonferroni":
            for pw in sorted_pathways:
                pw.adjusted_pvalue = min(pw.pvalue * n, 1.0)
        elif method == "benjamini_hochberg":
            for i, pw in enumerate(reversed(sorted_pathways)):
                rank = n - i
                if i == 0:
                    pw.adjusted_pvalue = min(pw.pvalue * n / rank, 1.0)
                else:
                    prev = sorted_pathways[rank].adjusted_pvalue if rank < n else 1.0
                    pw.adjusted_pvalue = min(pw.pvalue * n / rank, prev, 1.0)
        else:
            # No correction
            for pw in sorted_pathways:
                pw.adjusted_pvalue = pw.pvalue

        return sorted_pathways

    # ── Pathway Detail ──────────────────────────────────────────────

    async def get_pathway_detail(self, pathway_id: str) -> PathwayDetail:
        """Get detailed pathway information from KEGG or Reactome via MCP."""
        if pathway_id.startswith("R-"):
            # Reactome pathway
            result = await self._call_mcp_tool(
                "reactome_pathway_detail",
                {"pathway_id": pathway_id},
            )
        else:
            # KEGG pathway
            result = await self._call_mcp_tool(
                "kegg_pathway_detail",
                {"pathway_id": pathway_id},
            )

        genes = [
            PathwayGene(
                gene_id=g["gene_id"],
                gene_symbol=g["gene_symbol"],
                gene_name=g.get("gene_name"),
                position=g.get("position"),
                role=g.get("role"),
            )
            for g in result.get("genes", [])
        ]

        reactions = [
            PathwayReaction(
                reaction_id=r["reaction_id"],
                name=r["name"],
                substrates=r.get("substrates", []),
                products=r.get("products", []),
                enzymes=r.get("enzymes", []),
            )
            for r in result.get("reactions", [])
        ]

        return PathwayDetail(
            pathway_id=result["pathway_id"],
            name=result["name"],
            database=result.get("database", "kegg"),
            organism=result.get("organism", "Homo sapiens"),
            description=result.get("description"),
            image_url=result.get("image_url"),
            url=result.get("url"),
            genes=genes,
            reactions=reactions,
            num_genes=len(genes),
            num_reactions=len(reactions),
            category=result.get("category"),
        )

    # ── Interactions ────────────────────────────────────────────────

    async def get_interactions(self, request: InteractionRequest) -> InteractionResponse:
        """Get protein-protein interactions from STRING via MCP."""
        result = await self._call_mcp_tool(
            "string_interactions",
            {
                "gene_list": request.gene_list,
                "organism": request.organism,
                "score_threshold": request.score_threshold,
                "network_type": request.network_type,
            },
        )

        interactions = [
            ProteinInteraction(
                protein_a=i["protein_a"],
                protein_b=i["protein_b"],
                gene_a=i["gene_a"],
                gene_b=i["gene_b"],
                combined_score=i["combined_score"],
                experimental_score=i.get("experimental_score"),
                database_score=i.get("database_score"),
                textmining_score=i.get("textmining_score"),
                coexpression_score=i.get("coexpression_score"),
            )
            for i in result.get("interactions", [])
        ]

        proteins = set()
        for inter in interactions:
            proteins.add(inter.protein_a)
            proteins.add(inter.protein_b)

        return InteractionResponse(
            total_interactions=len(interactions),
            total_proteins=len(proteins),
            interactions=interactions,
            network_stats=result.get("network_stats", {}),
            organism=request.organism,
        )

    # ── Drug Targets ────────────────────────────────────────────────

    async def get_drug_targets(self, request: DrugTargetRequest) -> DrugTargetResponse:
        """Get drug target information for a set of genes via MCP."""
        result = await self._call_mcp_tool(
            "drug_target_lookup",
            {
                "gene_list": request.gene_list,
                "include_experimental": request.include_experimental,
            },
        )

        targets: list[GeneTarget] = []
        total_drugs = 0

        for target_data in result.get("targets", []):
            drugs = [
                DrugInfo(
                    drug_id=d["drug_id"],
                    drug_name=d["drug_name"],
                    drug_type=d.get("drug_type"),
                    mechanism_of_action=d.get("mechanism_of_action"),
                    approval_status=d.get("approval_status"),
                    indication=d.get("indication"),
                    source=d.get("source"),
                )
                for d in target_data.get("drugs", [])
            ]
            total_drugs += len(drugs)

            targets.append(
                GeneTarget(
                    gene_symbol=target_data["gene_symbol"],
                    gene_name=target_data.get("gene_name"),
                    uniprot_id=target_data.get("uniprot_id"),
                    drugs=drugs,
                    is_druggable=len(drugs) > 0,
                )
            )

        druggable_count = sum(1 for t in targets if t.is_druggable)

        return DrugTargetResponse(
            total_genes_queried=len(request.gene_list),
            druggable_genes=druggable_count,
            total_drugs=total_drugs,
            targets=targets,
        )

    # ── Phase 2: DB-backed CRUD ─────────────────────────────────────

    @staticmethod
    def _row_to_response(row: PathwayAnalysis) -> PathwayAnalysisResponse:
        """Convert a DB model to a Pydantic response."""
        return PathwayAnalysisResponse(
            id=row.id,
            org_id=row.org_id,
            project_id=row.project_id,
            gene_list=row.gene_list,
            organism=row.organism,
            enrichment_results=row.enrichment_results,
            interaction_network=row.interaction_network,
            drug_targets=row.drug_targets,
            summary=row.summary,
            status=row.status,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def create_analysis(
        self,
        request: PathwayAnalysisCreateRequest,
        db: AsyncSession,
    ) -> PathwayAnalysisResponse:
        """Create a full pathway analysis: enrichment + interactions + drug targets.

        Runs enrichment against requested databases, optionally queries STRING
        for protein-protein interactions, and optionally looks up drug targets.
        Results are persisted to the pathway_analyses table.
        """
        # Map organism name to taxonomy ID for MCP calls
        organism_tax_id = self._organism_to_taxid(request.organism)

        analysis = PathwayAnalysis(
            org_id=request.org_id,
            project_id=request.project_id,
            gene_list=request.gene_list,
            organism=request.organism,
            status="running",
        )
        db.add(analysis)
        await db.flush()

        try:
            # Enrichment analysis
            enrichment_req = EnrichmentRequest(
                gene_list=request.gene_list,
                organism=organism_tax_id,
                databases=request.databases,
                pvalue_threshold=request.pvalue_threshold,
            )
            enrichment = await self.enrichment_analysis(enrichment_req)
            analysis.enrichment_results = enrichment.model_dump(mode="json")

            # Interactions (optional)
            if request.include_interactions:
                interaction_req = InteractionRequest(
                    gene_list=request.gene_list,
                    organism=organism_tax_id,
                    score_threshold=request.interaction_score_threshold,
                )
                interactions = await self.get_interactions(interaction_req)
                analysis.interaction_network = interactions.model_dump(mode="json")

            # Drug targets (optional)
            if request.include_drug_targets:
                drug_req = DrugTargetRequest(gene_list=request.gene_list)
                drug_results = await self.get_drug_targets(drug_req)
                analysis.drug_targets = drug_results.model_dump(mode="json")

            # Generate a brief AI summary
            analysis.summary = self._generate_summary(
                enrichment_count=len(enrichment.enriched_pathways),
                interaction_count=(
                    interactions.total_interactions
                    if request.include_interactions
                    else 0
                ),
                druggable_count=(
                    drug_results.druggable_genes
                    if request.include_drug_targets
                    else 0
                ),
                gene_count=len(request.gene_list),
                organism=request.organism,
            )

            analysis.status = "complete"

        except Exception as exc:
            analysis.status = "error"
            analysis.summary = f"Analysis failed: {exc}"

        await db.flush()
        return self._row_to_response(analysis)

    async def get_analysis(
        self,
        analysis_id: uuid.UUID,
        db: AsyncSession,
    ) -> PathwayAnalysisResponse:
        """Retrieve a stored pathway analysis by ID."""
        result = await db.execute(
            select(PathwayAnalysis).where(PathwayAnalysis.id == analysis_id)
        )
        row = result.scalar_one()
        return self._row_to_response(row)

    async def list_analyses(
        self,
        project_id: uuid.UUID,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 20,
    ) -> PathwayAnalysisListResponse:
        """List pathway analyses for a project."""
        offset = (page - 1) * page_size

        count_result = await db.execute(
            select(func.count()).select_from(PathwayAnalysis).where(
                PathwayAnalysis.project_id == project_id
            )
        )
        total = count_result.scalar_one()

        result = await db.execute(
            select(PathwayAnalysis)
            .where(PathwayAnalysis.project_id == project_id)
            .order_by(PathwayAnalysis.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        rows = result.scalars().all()

        return PathwayAnalysisListResponse(
            items=[self._row_to_response(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    @staticmethod
    def _organism_to_taxid(organism: str) -> str:
        """Convert organism name to NCBI taxonomy ID."""
        mapping = {
            "Homo sapiens": "9606",
            "Mus musculus": "10090",
            "Rattus norvegicus": "10116",
            "Danio rerio": "7955",
            "Drosophila melanogaster": "7227",
            "Caenorhabditis elegans": "6239",
            "Saccharomyces cerevisiae": "4932",
            "Arabidopsis thaliana": "3702",
            "Escherichia coli": "562",
        }
        return mapping.get(organism, organism)

    @staticmethod
    def _generate_summary(
        enrichment_count: int,
        interaction_count: int,
        druggable_count: int,
        gene_count: int,
        organism: str,
    ) -> str:
        """Generate a brief textual summary of the pathway analysis."""
        parts = [
            f"Pathway analysis of {gene_count} genes in {organism}.",
        ]
        if enrichment_count > 0:
            parts.append(
                f"Found {enrichment_count} significantly enriched pathways."
            )
        else:
            parts.append("No significantly enriched pathways found.")

        if interaction_count > 0:
            parts.append(
                f"Identified {interaction_count} protein-protein interactions."
            )

        if druggable_count > 0:
            parts.append(
                f"{druggable_count} gene(s) are associated with known drug targets."
            )

        return " ".join(parts)
