"""Pydantic v2 schemas for the sequence service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class SequenceType(str, Enum):
    """Supported sequence types."""

    PROTEIN = "protein"
    DNA = "dna"
    RNA = "rna"
    UNKNOWN = "unknown"


class JobStatus(str, Enum):
    """BLAST job statuses."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


# ── Sequence Search ─────────────────────────────────────────────────


class SequenceSearchRequest(BaseModel):
    """Similarity search request via vector embeddings."""

    sequence: str = Field(..., min_length=1, max_length=50000, description="Protein or DNA sequence")
    database: str = Field(default="uniprot", description="Target database to search")
    top_k: int = Field(default=10, ge=1, le=100, description="Number of results to return")
    similarity_threshold: float = Field(
        default=0.7, ge=0.0, le=1.0, description="Minimum similarity score"
    )


class SequenceHit(BaseModel):
    """A single similarity search hit."""

    id: str
    accession: str
    name: str
    organism: str | None = None
    similarity_score: float
    sequence_length: int
    description: str | None = None


class SequenceSearchResponse(BaseModel):
    """Similarity search results."""

    query_length: int
    query_type: SequenceType
    database: str
    total_hits: int
    hits: list[SequenceHit]
    search_time_ms: float


# ── BLAST ────────────────────────────────────────────────────────────


class BlastProgram(str, Enum):
    """BLAST program types."""

    BLASTP = "blastp"
    BLASTN = "blastn"
    BLASTX = "blastx"
    TBLASTN = "tblastn"
    TBLASTX = "tblastx"


class BlastSubmitRequest(BaseModel):
    """Submit a BLAST search job."""

    sequence: str = Field(..., min_length=1, max_length=50000)
    program: BlastProgram = BlastProgram.BLASTP
    database: str = Field(default="nr", description="BLAST database name")
    evalue: float = Field(default=0.001, gt=0, description="E-value threshold")
    max_results: int = Field(default=50, ge=1, le=500, description="Maximum number of hits")
    word_size: int | None = Field(default=None, description="Word size for initial match")
    matrix: str | None = Field(default=None, description="Scoring matrix (e.g., BLOSUM62)")


class BlastAlignment(BaseModel):
    """A single BLAST alignment."""

    subject_id: str
    subject_accession: str
    subject_description: str
    identity_percent: float
    alignment_length: int
    mismatches: int
    gap_opens: int
    query_start: int
    query_end: int
    subject_start: int
    subject_end: int
    evalue: float
    bit_score: float
    query_sequence: str
    subject_sequence: str
    midline: str


class BlastJobResponse(BaseModel):
    """BLAST job status and results."""

    job_id: uuid.UUID
    status: JobStatus
    program: BlastProgram
    database: str
    submitted_at: datetime
    completed_at: datetime | None = None
    query_length: int | None = None
    total_hits: int | None = None
    alignments: list[BlastAlignment] = Field(default_factory=list)
    error_message: str | None = None


# ── Validation ───────────────────────────────────────────────────────


class SequenceValidateRequest(BaseModel):
    """Request to validate and classify a sequence."""

    sequence: str = Field(..., min_length=1, max_length=100000)


class SequenceValidationResult(BaseModel):
    """Validation and classification result."""

    is_valid: bool
    sequence_type: SequenceType
    length: int
    has_ambiguous: bool
    ambiguous_count: int
    invalid_characters: list[str] = Field(default_factory=list)
    cleaned_sequence: str


# ── Annotation ───────────────────────────────────────────────────────


class SequenceAnnotateRequest(BaseModel):
    """Request basic sequence annotations."""

    sequence: str = Field(..., min_length=1, max_length=50000)
    sequence_type: SequenceType | None = None


class AminoAcidComposition(BaseModel):
    """Amino acid composition details."""

    residue: str
    count: int
    percentage: float


class NucleotideComposition(BaseModel):
    """Nucleotide composition details."""

    base: str
    count: int
    percentage: float


class SequenceAnnotation(BaseModel):
    """Basic sequence annotations."""

    sequence_type: SequenceType
    length: int
    molecular_weight: float | None = None
    gc_content: float | None = None
    isoelectric_point: float | None = None
    amino_acid_composition: list[AminoAcidComposition] | None = None
    nucleotide_composition: list[NucleotideComposition] | None = None
    extinction_coefficient: float | None = None
    instability_index: float | None = None
    aromaticity: float | None = None
