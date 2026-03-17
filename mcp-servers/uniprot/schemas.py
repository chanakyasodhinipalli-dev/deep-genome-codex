"""Input/output Pydantic models for UniProt MCP server tools."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ── Shared models ────────────────────────────────────────────────────────────


class GoCategory(str, Enum):
    molecular_function = "molecular_function"
    biological_process = "biological_process"
    cellular_component = "cellular_component"


class GoTerm(BaseModel):
    id: str = Field(..., description="GO identifier, e.g. GO:0005524")
    term: str = Field(..., description="GO term name")
    category: GoCategory = Field(..., description="GO ontology category")


class ProteinFeature(BaseModel):
    type: str = Field(..., description="Feature type, e.g. Domain, Binding site, Active site")
    description: str = Field("", description="Feature description")
    start: int = Field(..., ge=1, description="Start position in the sequence")
    end: int = Field(..., ge=1, description="End position in the sequence")
    evidence: str = Field("", description="Evidence code or source")


# ── search_proteins ──────────────────────────────────────────────────────────


class ProteinSearchInput(BaseModel):
    query: str = Field(..., min_length=1, description="Free-text or advanced UniProt query")
    organism: Optional[str] = Field(
        None,
        description="Organism name or NCBI taxonomy ID to filter by, e.g. 'Homo sapiens' or '9606'",
    )
    reviewed_only: bool = Field(
        True,
        description="If True, restrict to Swiss-Prot (reviewed) entries only",
    )
    limit: int = Field(25, ge=1, le=500, description="Maximum number of results to return")


class ProteinEntry(BaseModel):
    accession: str
    entry_name: str = ""
    protein_name: str = ""
    gene_names: list[str] = Field(default_factory=list)
    organism: str = ""
    length: int = 0
    reviewed: bool = False


class ProteinSearchResult(BaseModel):
    query: str
    total_results: int = 0
    entries: list[ProteinEntry]


# ── get_protein ──────────────────────────────────────────────────────────────


class ProteinDetailInput(BaseModel):
    accession: str = Field(
        ...,
        min_length=4,
        description="UniProt accession, e.g. P69905",
    )


class ProteinDetail(BaseModel):
    accession: str
    entry_name: str = ""
    protein_name: str = ""
    gene_names: list[str] = Field(default_factory=list)
    organism: str = ""
    sequence: str = ""
    length: int = 0
    molecular_weight: int = 0
    function_description: str = ""
    subcellular_location: list[str] = Field(default_factory=list)
    go_terms: list[GoTerm] = Field(default_factory=list)
    cross_references: dict[str, list[str]] = Field(default_factory=dict)
    features: list[ProteinFeature] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    created_date: str = ""
    modified_date: str = ""


# ── search_by_sequence ───────────────────────────────────────────────────────


class SequenceSearchInput(BaseModel):
    sequence: str = Field(..., min_length=5, description="Amino-acid sequence to search")
    database: str = Field(
        "swissprot",
        pattern=r"^(swissprot|trembl)$",
        description="UniProt section: swissprot (reviewed) or trembl (unreviewed)",
    )
    threshold: float = Field(
        0.5,
        ge=0.0,
        le=1.0,
        description="Minimum identity fraction (0-1) to include in results",
    )


class SequenceHit(BaseModel):
    accession: str
    entry_name: str = ""
    protein_name: str = ""
    organism: str = ""
    identity: float = Field(..., ge=0, le=100, description="Percent sequence identity")
    alignment_length: int = 0
    evalue: float = 0.0
    score: float = 0.0


class SequenceSearchResult(BaseModel):
    query_length: int
    database: str
    hits: list[SequenceHit]


# ── get_protein_features ─────────────────────────────────────────────────────


class ProteinFeaturesInput(BaseModel):
    accession: str = Field(..., min_length=4, description="UniProt accession")


class ProteinFeaturesResult(BaseModel):
    accession: str
    features: list[ProteinFeature]
    total_features: int = 0


# ── get_protein_function ─────────────────────────────────────────────────────


class ProteinFunctionInput(BaseModel):
    accession: str = Field(..., min_length=4, description="UniProt accession")


class CatalyticActivity(BaseModel):
    reaction: str = ""
    ec_number: str = ""


class ProteinFunctionResult(BaseModel):
    accession: str
    function_description: str = ""
    catalytic_activities: list[CatalyticActivity] = Field(default_factory=list)
    pathway: list[str] = Field(default_factory=list)
    subunit_structure: str = ""
    tissue_specificity: str = ""
    involvement_in_disease: list[str] = Field(default_factory=list)
