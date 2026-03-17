"""Input/output Pydantic models for structure prediction tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── ESMFold ──────────────────────────────────────────────────────────────────

class ESMFoldInput(BaseModel):
    sequence: str = Field(
        ...,
        min_length=5,
        max_length=2048,
        description="Protein amino-acid sequence (single-letter code)",
    )


# ── Chai-1 ───────────────────────────────────────────────────────────────────

class ChaiInput(BaseModel):
    sequences: list[str] = Field(
        ...,
        min_length=1,
        description="List of protein chain sequences for complex prediction",
    )
    ligands: list[str] | None = Field(
        None,
        description="Optional SMILES strings for ligand molecules",
    )


# ── Quality assessment ──────────────────────────────────────────────────────

class QualityInput(BaseModel):
    pdb_data: str = Field(..., min_length=10, description="PDB-format structure data")


# ── Outputs ──────────────────────────────────────────────────────────────────

class PDBResult(BaseModel):
    pdb_data: str = Field(..., description="PDB-format structure string")
    plddt_scores: list[float] = Field(
        default_factory=list,
        description="Per-residue pLDDT confidence scores (0–100)",
    )
    mean_plddt: float = Field(..., ge=0, le=100, description="Mean pLDDT score")
    model_name: str = Field(..., description="Prediction model used")
    prediction_time_seconds: float = Field(
        ..., ge=0, description="Wall-clock prediction time"
    )


class LowConfidenceRegion(BaseModel):
    start: int = Field(..., ge=1)
    end: int = Field(..., ge=1)
    mean_plddt: float = Field(..., ge=0, le=100)


class QualityMetrics(BaseModel):
    mean_plddt: float = Field(..., ge=0, le=100)
    pct_high_confidence: float = Field(
        ..., ge=0, le=100,
        description="Percentage of residues with pLDDT > 70",
    )
    pct_very_high_confidence: float = Field(
        ..., ge=0, le=100,
        description="Percentage of residues with pLDDT > 90",
    )
    low_confidence_regions: list[LowConfidenceRegion] = Field(default_factory=list)
    ptm: float | None = Field(None, ge=0, le=1, description="Predicted TM-score")
    iptm: float | None = Field(
        None, ge=0, le=1,
        description="Interface predicted TM-score (for complexes)",
    )
    pae_mean: float | None = Field(
        None, ge=0,
        description="Mean predicted aligned error (Angstroms)",
    )
    verdict: str = Field(
        "",
        description="Quality verdict: high, medium, low, very_low",
    )


# ── Boltz-2 ─────────────────────────────────────────────────────────────────

class BoltzInput(BaseModel):
    sequences: list[str] = Field(
        ...,
        min_length=1,
        description="List of protein chain sequences",
    )
    ligands: list[str] | None = Field(
        None,
        description="Optional SMILES strings for ligand molecules",
    )
    nucleic_acids: list[str] | None = Field(
        None,
        description="Optional nucleic acid sequences (DNA/RNA) for complex prediction",
    )


# ── Model selection ──────────────────────────────────────────────────────────

class ModelSelectionInput(BaseModel):
    sequences: list[str] = Field(..., min_length=1)
    ligands: list[str] | None = None
    sequence_lengths: list[int] = Field(default_factory=list)
    chain_count: int = 1


class ModelRecommendation(BaseModel):
    recommended_model: str = Field(
        ...,
        description="Recommended model: chai-1, boltz-2, or esmfold",
    )
    reasoning: str = ""
    parameters: dict = Field(default_factory=dict)


# ── Structure annotation ────────────────────────────────────────────────────

class BoltzAffinityInput(BaseModel):
    """Input for Boltz-2 binding affinity prediction."""

    pdb_data: str = Field(
        ..., min_length=10,
        description="PDB-format structure data from Boltz-2 prediction",
    )
    sequences: list[str] = Field(
        ..., min_length=2,
        description="Amino acid sequences of the interacting chains",
    )
    ligand_smiles: list[str] | None = Field(
        None,
        description="SMILES strings for ligand molecules in the complex",
    )


class AffinityPair(BaseModel):
    """Binding affinity result for a pair of interacting chains."""

    chain_a: str = Field(default="A")
    chain_b: str = Field(default="B")
    predicted_kd_nm: float = Field(..., description="Predicted Kd in nanomolar")
    predicted_delta_g_kcal: float = Field(..., description="Predicted binding free energy")
    confidence: float = Field(..., ge=0.0, le=1.0)
    interface_residues_a: list[int] = Field(default_factory=list)
    interface_residues_b: list[int] = Field(default_factory=list)
    contact_area_sq_angstroms: float = Field(default=0.0)
    hydrogen_bonds: int = Field(default=0)
    salt_bridges: int = Field(default=0)


class AffinityResult(BaseModel):
    """Output from binding affinity prediction."""

    affinity_pairs: list[AffinityPair] = Field(default_factory=list)
    overall_complex_stability: float = Field(
        default=0.0, description="Overall complex stability score (0-1)",
    )
    model_name: str = "Boltz-2 Affinity"


class AnnotationInput(BaseModel):
    pdb_data: str = Field(..., min_length=10)
    annotation_types: list[str] = Field(
        default_factory=lambda: ["binding_sites", "domains", "variant_hotspots"],
        description="Types of annotations to compute",
    )


class StructureAnnotation(BaseModel):
    annotation_type: str
    residue_start: int
    residue_end: int
    chain_id: str = "A"
    label: str = ""
    description: str = ""
    confidence: float = Field(0.0, ge=0, le=1)
    color: str = Field("", description="Suggested hex color for visualization")


class AnnotationResult(BaseModel):
    annotations: list[StructureAnnotation]
    model_name: str = ""
