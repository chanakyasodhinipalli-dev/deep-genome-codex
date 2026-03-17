"""Input/output Pydantic models for sequence search tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── BLAST ────────────────────────────────────────────────────────────────────

class BlastInput(BaseModel):
    sequence: str = Field(..., min_length=5, description="Query sequence (nucleotide or protein)")
    database: str = Field(
        "nr",
        pattern=r"^(nr|swissprot|pdb)$",
        description="Target database: nr, swissprot, or pdb",
    )
    program: str = Field(
        "blastp",
        pattern=r"^(blastp|blastn|blastx|tblastn|tblastx)$",
        description="BLAST program to use",
    )
    evalue: float = Field(10.0, gt=0, description="E-value threshold")


class BlastAlignment(BaseModel):
    query_start: int
    query_end: int
    subject_start: int
    subject_end: int
    query_seq: str
    subject_seq: str
    midline: str


class BlastHit(BaseModel):
    accession: str
    description: str
    evalue: float
    bitscore: float
    identity: float = Field(..., ge=0, le=100, description="Percent identity")
    alignment: BlastAlignment


class BlastResults(BaseModel):
    program: str
    database: str
    query_length: int
    hits: list[BlastHit]
    search_id: str


# ── HMMER ────────────────────────────────────────────────────────────────────

class HmmerInput(BaseModel):
    sequence: str = Field(..., min_length=5, description="Protein sequence")
    database: str = Field(
        "pfam",
        pattern=r"^(pfam|tigrfam)$",
        description="HMM database: pfam or tigrfam",
    )
    evalue: float = Field(1e-5, gt=0, description="E-value threshold")


class HmmerDomain(BaseModel):
    name: str
    accession: str
    evalue: float
    score: float
    description: str
    env_from: int
    env_to: int


class HmmerResults(BaseModel):
    query_length: int
    database: str
    domains: list[HmmerDomain]
    total_hits: int


# ── Foldseek ─────────────────────────────────────────────────────────────────

class FoldseekInput(BaseModel):
    pdb_data: str = Field(..., min_length=10, description="PDB-format structure data")
    database: str = Field(
        "pdb100",
        description="Foldseek database to search",
    )
    mode: str = Field(
        "3diaa",
        pattern=r"^(3diaa|tmalign)$",
        description="Search mode: 3diaa or tmalign",
    )


class FoldseekHit(BaseModel):
    pdb_id: str
    chain: str
    tmscore: float = Field(..., ge=0, le=1)
    rmsd: float = Field(..., ge=0)
    aligned_length: int
    description: str = ""


class FoldseekResults(BaseModel):
    query_length: int
    database: str
    mode: str
    structural_hits: list[FoldseekHit]
