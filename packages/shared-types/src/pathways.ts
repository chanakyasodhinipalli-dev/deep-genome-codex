/** Type of node in a pathway network graph. */
export type PathwayNodeType =
  | "gene"
  | "protein"
  | "metabolite"
  | "complex"
  | "drug"
  | "disease";

/** A node in the pathway interaction network. */
export interface PathwayNode {
  id: string;
  name: string;
  type: PathwayNodeType;
  /** Expression level (log2 fold-change), used for color gradient. */
  expressionLevel: number | null;
  /** Whether this node is a known drug target. */
  isDrugTarget: boolean;
  /** Number of connections (degree centrality). */
  degree: number;
  /** Additional metadata. */
  metadata: Record<string, unknown>;
}

/** Type of interaction between pathway nodes. */
export type InteractionType =
  | "physical"
  | "functional"
  | "regulatory"
  | "catalytic"
  | "inhibitory";

/** An edge representing an interaction in the pathway network. */
export interface PathwayEdge {
  id: string;
  source: string;
  target: string;
  interactionType: InteractionType;
  /** Confidence score for the interaction (0-1). */
  confidenceScore: number;
  /** Data source for the interaction (e.g. STRING, BioGRID). */
  dataSource: string;
  /** Additional metadata. */
  metadata: Record<string, unknown>;
}

/** Source database for pathway enrichment. */
export type EnrichmentSource = "KEGG" | "Reactome" | "GO_BP" | "GO_MF" | "GO_CC" | "WikiPathways";

/** Result row from pathway enrichment analysis. */
export interface EnrichmentResult {
  id: string;
  pathwayId: string;
  pathwayName: string;
  source: EnrichmentSource;
  pValue: number;
  adjustedPValue: number;
  /** Number of input genes that overlap with the pathway. */
  overlapCount: number;
  /** Total genes in the pathway. */
  pathwaySize: number;
  /** Gene symbols in the overlap. */
  overlapGenes: string[];
  /** Fold enrichment. */
  foldEnrichment: number;
}

/** A potential drug target identified from pathway analysis. */
export interface DrugTarget {
  id: string;
  geneSymbol: string;
  proteinName: string;
  /** Known drug interactions. */
  drugs: Array<{
    name: string;
    status: "approved" | "experimental" | "investigational";
    mechanism: string;
  }>;
  /** Druggability score (0-1). */
  druggabilityScore: number;
  /** Pathways this target appears in. */
  pathways: string[];
}

/** Request payload for pathway enrichment analysis. */
export interface PathwayAnalysisRequest {
  genes: string[];
  organism: string;
  sources?: EnrichmentSource[];
  pValueCutoff?: number;
  includeNetwork?: boolean;
}

/** Full result of a pathway analysis. */
export interface PathwayAnalysisResult {
  id: string;
  enrichment: EnrichmentResult[];
  nodes: PathwayNode[];
  edges: PathwayEdge[];
  drugTargets: DrugTarget[];
  hubGenes: Array<{ symbol: string; degree: number; betweenness: number }>;
  aiSummary: string;
  createdAt: string;
}
