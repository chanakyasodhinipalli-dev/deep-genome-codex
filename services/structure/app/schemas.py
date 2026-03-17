"""Pydantic v2 schemas for the structure service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class PredictionModel(str, Enum):
    """Supported structure prediction models."""

    ESMFOLD = "esmfold"
    CHAI_1 = "chai-1"
    BOLTZ_2 = "boltz-2"


class JobStatus(str, Enum):
    """Prediction job statuses."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


# ── Prediction ───────────────────────────────────────────────────────


class SequenceInput(BaseModel):
    """A single sequence for structure prediction."""

    id: str = Field(default="chain_A", description="Chain identifier")
    sequence: str = Field(..., min_length=1, max_length=2500)


class LigandInput(BaseModel):
    """Optional ligand for co-folding models (Chai-1, Boltz-2)."""

    smiles: str = Field(..., description="SMILES string of the ligand")
    name: str | None = None


class PredictionRequest(BaseModel):
    """Submit a structure prediction job."""

    sequences: list[SequenceInput] = Field(..., min_length=1, max_length=10)
    model: PredictionModel = PredictionModel.ESMFOLD
    ligands: list[LigandInput] = Field(default_factory=list)
    num_models: int = Field(default=1, ge=1, le=5, description="Number of models to generate")
    relax: bool = Field(default=False, description="Run energy minimization on output")
    project_id: uuid.UUID | None = None


class QualityMetrics(BaseModel):
    """Per-model quality assessment metrics."""

    plddt_mean: float = Field(..., description="Mean predicted LDDT score (0-100)")
    plddt_per_residue: list[float] = Field(default_factory=list)
    ptm: float | None = Field(default=None, description="Predicted TM-score")
    iptm: float | None = Field(default=None, description="Interface predicted TM-score")
    pae_mean: float | None = Field(default=None, description="Mean predicted aligned error")
    clash_score: float | None = None
    ramachandran_favored: float | None = None
    ramachandran_outliers: float | None = None


class PredictionResult(BaseModel):
    """A single predicted structure model."""

    model_number: int
    pdb_url: str
    quality: QualityMetrics
    num_residues: int
    num_chains: int


class PredictionResponse(BaseModel):
    """Structure prediction job status and results."""

    job_id: uuid.UUID
    status: JobStatus
    model: PredictionModel
    submitted_at: datetime
    completed_at: datetime | None = None
    total_residues: int | None = None
    results: list[PredictionResult] = Field(default_factory=list)
    error_message: str | None = None
    progress_percent: float = 0.0


# ── PDB Download ─────────────────────────────────────────────────────


class PDBDownloadResponse(BaseModel):
    """Presigned URL for PDB file download."""

    job_id: uuid.UUID
    download_url: str
    filename: str
    size_bytes: int
    expires_in_seconds: int = 3600


# ── Quality Assessment ───────────────────────────────────────────────


class QualityAssessmentRequest(BaseModel):
    """Request quality assessment on an existing structure."""

    pdb_content: str = Field(..., description="PDB file content as string")
    model: PredictionModel | None = Field(
        default=None,
        description="If provided, use model-specific quality metrics",
    )


class QualityAssessmentResponse(BaseModel):
    """Quality assessment results for a structure."""

    num_residues: int
    num_chains: int
    quality: QualityMetrics
    warnings: list[str] = Field(default_factory=list)


# ── Phase 2: DB-backed Structure Predictions ─────────────────────────


class StructurePredictionRequest(BaseModel):
    """Create a structure prediction stored in the database."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    sequences: list[str] = Field(..., min_length=1, description="Amino acid sequences")
    ligands: list[str] = Field(default_factory=list, description="SMILES strings for ligands")
    model: PredictionModel = PredictionModel.ESMFOLD


class QualityMetricsResponse(BaseModel):
    """Quality metrics returned from a stored prediction."""

    mean_plddt: float | None = None
    ptm: float | None = None
    iptm: float | None = None
    per_residue_plddt: list[float] = Field(default_factory=list)
    pae_matrix: list[list[float]] | None = None


class StructureAnnotations(BaseModel):
    """AI-generated annotations for a structure."""

    binding_sites: list[dict] = Field(default_factory=list)
    domains: list[dict] = Field(default_factory=list)
    variant_hotspots: list[dict] = Field(default_factory=list)


class StructurePredictionResponse(BaseModel):
    """A stored structure prediction record."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    sequences: list[str]
    ligands: list[str] = Field(default_factory=list)
    model: str
    pdb_data: str | None = None
    mmcif_data: str | None = None
    quality_metrics: QualityMetricsResponse | None = None
    annotations: StructureAnnotations | None = None
    s3_key: str | None = None
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class StructureListResponse(BaseModel):
    """Paginated list of structure predictions."""

    items: list[StructurePredictionResponse]
    total: int
    page: int = 1
    page_size: int = 20


class StructureCompareRequest(BaseModel):
    """Compare two structures by their prediction IDs."""

    structure_id_a: uuid.UUID
    structure_id_b: uuid.UUID


class StructureCompareResponse(BaseModel):
    """Structure comparison results."""

    structure_id_a: uuid.UUID
    structure_id_b: uuid.UUID
    rmsd: float = Field(..., description="Root Mean Square Deviation in angstroms")
    tm_score: float = Field(..., description="TM-score (0 to 1)")
    aligned_residues: int
    total_residues_a: int
    total_residues_b: int
    alignment_coverage: float
    per_residue_distances: list[float] = Field(default_factory=list)


# ── Phase 4: Boltz-2 Binding Affinity ───────────────────────────────


class AffinityInteraction(BaseModel):
    """A single predicted binding interaction."""

    chain_a: str = Field(..., description="First interacting chain ID")
    chain_b: str = Field(..., description="Second interacting chain ID")
    interface_residues_a: list[int] = Field(default_factory=list)
    interface_residues_b: list[int] = Field(default_factory=list)
    contact_area_sq_angstroms: float = Field(0.0, description="Buried surface area")
    hydrogen_bonds: int = Field(0, description="Number of predicted hydrogen bonds")
    salt_bridges: int = Field(0, description="Number of predicted salt bridges")


class AffinityScore(BaseModel):
    """Binding affinity prediction result."""

    predicted_kd_nm: float = Field(..., description="Predicted dissociation constant in nanomolar")
    predicted_delta_g_kcal: float = Field(..., description="Predicted binding free energy (kcal/mol)")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Prediction confidence")
    method: str = Field(default="boltz-2", description="Method used for affinity prediction")


class Boltz2PredictionRequest(BaseModel):
    """Request body for Boltz-2 structure prediction with binding affinity."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    sequences: list[str] = Field(..., min_length=1, description="Amino acid sequences for complex chains")
    ligands: list[str] = Field(default_factory=list, description="SMILES strings for ligand molecules")
    nucleic_acids: list[str] = Field(default_factory=list, description="DNA/RNA sequences for nucleic acid chains")
    binding_affinity_mode: bool = Field(
        default=False,
        description="Enable binding affinity prediction between chains",
    )
    num_seeds: int = Field(default=5, ge=1, le=20, description="Number of random seeds for sampling")


class Boltz2PredictionResponse(BaseModel):
    """Response from Boltz-2 prediction with affinity scores."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    sequences: list[str]
    ligands: list[str] = Field(default_factory=list)
    nucleic_acids: list[str] = Field(default_factory=list)
    model: str = "boltz-2"
    pdb_data: str | None = None
    mmcif_data: str | None = None
    quality_metrics: QualityMetricsResponse | None = None
    affinity_scores: list[AffinityScore] = Field(default_factory=list)
    interactions: list[AffinityInteraction] = Field(default_factory=list)
    s3_key: str | None = None
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
