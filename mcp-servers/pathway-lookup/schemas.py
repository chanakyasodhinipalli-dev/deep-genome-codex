"""Input/output Pydantic models for pathway lookup tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Pathway enrichment ──────────────────────────────────────────────────────

class PathwayInput(BaseModel):
    gene_list: list[str] = Field(
        ..., min_length=1, description="List of gene symbols (e.g. ['TP53', 'BRCA1'])"
    )
    organism: str = Field(
        "hsa",
        description="KEGG organism code (e.g. 'hsa' for human, 'mmu' for mouse)",
    )


class PathwayEntry(BaseModel):
    id: str = Field(..., description="KEGG pathway ID (e.g. 'hsa04110')")
    name: str
    pvalue: float
    genes_found: list[str]
    total_genes: int
    organism: str


class PathwayEnrichment(BaseModel):
    organism: str
    query_genes: list[str]
    pathways: list[PathwayEntry]


# ── Interaction network ────────────────────────────────────────────────────

class InteractionInput(BaseModel):
    protein: str = Field(..., description="Protein name or identifier")
    confidence: float = Field(
        0.7,
        ge=0,
        le=1,
        description="Minimum combined confidence score (0–1)",
    )
    organism: int = Field(
        9606,
        description="NCBI taxonomy ID (9606=human, 10090=mouse)",
    )


class InteractionNode(BaseModel):
    id: str
    name: str
    annotation: str = ""


class InteractionEdge(BaseModel):
    source: str
    target: str
    score: float = Field(..., ge=0, le=1)
    interaction_type: str = ""


class InteractionNetwork(BaseModel):
    query_protein: str
    nodes: list[InteractionNode]
    edges: list[InteractionEdge]


# ── Drug targets ────────────────────────────────────────────────────────────

class DrugTargetInput(BaseModel):
    gene: str = Field(..., description="Gene symbol (e.g. 'EGFR')")


class DrugEntry(BaseModel):
    name: str
    type: str = Field("", description="Drug type (e.g. 'Small molecule', 'Antibody')")
    phase: int = Field(0, ge=0, le=4, description="Max clinical trial phase")
    mechanism: str = ""
    disease: str = ""


class DrugTargetInfo(BaseModel):
    gene: str
    drugs: list[DrugEntry]
