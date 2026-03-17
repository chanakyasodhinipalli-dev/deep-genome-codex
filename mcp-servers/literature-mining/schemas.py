"""Input/output Pydantic models for literature mining tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Literature search ───────────────────────────────────────────────────────

class SearchLiteratureInput(BaseModel):
    query: str = Field(..., min_length=2, description="Search query string")
    databases: list[str] = Field(
        default=["pubmed"],
        description="Databases to search: pubmed, biorxiv, medrxiv",
    )
    max_results: int = Field(20, ge=1, le=100, description="Maximum number of results")


class PaperSummary(BaseModel):
    id: str
    title: str
    authors: list[str]
    journal: str = ""
    year: int = 0
    abstract_snippet: str = Field("", description="First ~300 chars of abstract")
    source: str = Field(..., description="Source database (pubmed, biorxiv, medrxiv)")
    doi: str = ""


class PaperResults(BaseModel):
    query: str
    total_found: int
    papers: list[PaperSummary]


# ── Paper details ───────────────────────────────────────────────────────────

class PaperDetailInput(BaseModel):
    paper_id: str = Field(..., description="PubMed ID (PMID) or bioRxiv DOI")
    source: str = Field(
        "pubmed",
        pattern=r"^(pubmed|biorxiv|medrxiv)$",
        description="Source database",
    )


class PaperDetail(BaseModel):
    id: str
    title: str
    authors: list[str]
    journal: str = ""
    year: int = 0
    abstract: str = ""
    mesh_terms: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list, description="Referenced PMIDs or DOIs")
    doi: str = ""
    pmcid: str = ""


# ── Gene association extraction ────────────────────────────────────────────

class GeneAssociationInput(BaseModel):
    paper_id: str = Field(..., description="PubMed ID (PMID)")


class GeneReference(BaseModel):
    symbol: str
    mentions_count: int
    context_sentences: list[str] = Field(
        default_factory=list,
        description="Sentences containing the gene mention",
    )


class GeneAssociations(BaseModel):
    paper_id: str
    genes: list[GeneReference]
