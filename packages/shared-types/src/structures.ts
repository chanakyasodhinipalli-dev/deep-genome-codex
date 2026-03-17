/** Supported structure prediction models. */
export type StructurePredictionModel = "chai-1" | "boltz-2" | "esmfold";

/** Request payload for a structure prediction job. */
export interface StructurePredictionRequest {
  sequences: string[];
  ligands?: string[];
  model: StructurePredictionModel;
}

/** Result of a structure prediction job. */
export interface StructurePredictionResult {
  id: string;
  /** PDB-format coordinate data. */
  pdbData: string;
  /** Overall prediction confidence (0-1). */
  confidence: number;
  /** Per-residue pLDDT confidence scores. */
  plddt: number[];
  /** Predicted Aligned Error matrix (optional). */
  pae?: number[][];
  model: StructurePredictionModel;
  createdAt: string;
}

/** Aggregate quality metrics for a predicted structure. */
export interface QualityMetrics {
  /** Mean pLDDT across all residues. */
  meanPlddt: number;
  /** Fraction of residues with pLDDT > 70. */
  percentHighConfidence: number;
  /** MolProbity clash score (optional). */
  clashScore?: number;
}

/** Type of annotation to overlay on a 3D structure. */
export type AnnotationType =
  | "binding_site"
  | "variant_hotspot"
  | "domain_boundary"
  | "active_site"
  | "mutation";

/** An annotation overlay on a 3D protein structure. */
export interface StructureAnnotation {
  id: string;
  type: AnnotationType;
  residueRange: [number, number];
  label: string;
  color: string;
  description?: string;
  confidence?: number;
}
