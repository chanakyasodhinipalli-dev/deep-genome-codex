import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type PathwayNodeType =
  | "gene"
  | "protein"
  | "metabolite"
  | "complex"
  | "drug"
  | "disease";

export type InteractionType =
  | "physical"
  | "functional"
  | "regulatory"
  | "catalytic"
  | "inhibitory";

export type EnrichmentSource =
  | "KEGG"
  | "Reactome"
  | "GO_BP"
  | "GO_MF"
  | "GO_CC"
  | "WikiPathways";

export interface PathwayNode {
  id: string;
  name: string;
  type: PathwayNodeType;
  expressionLevel: number | null;
  isDrugTarget: boolean;
  degree: number;
  metadata: Record<string, unknown>;
}

export interface PathwayEdge {
  id: string;
  source: string;
  target: string;
  interactionType: InteractionType;
  confidenceScore: number;
  dataSource: string;
  metadata: Record<string, unknown>;
}

export interface EnrichmentResult {
  id: string;
  pathwayId: string;
  pathwayName: string;
  source: EnrichmentSource;
  pValue: number;
  adjustedPValue: number;
  overlapCount: number;
  pathwaySize: number;
  overlapGenes: string[];
  foldEnrichment: number;
}

export interface DrugTarget {
  id: string;
  geneSymbol: string;
  proteinName: string;
  drugs: Array<{
    name: string;
    status: "approved" | "experimental" | "investigational";
    mechanism: string;
  }>;
  druggabilityScore: number;
  pathways: string[];
}

export interface HubGene {
  symbol: string;
  degree: number;
  betweenness: number;
}

export interface PathwayAnalysisRequest {
  genes: string[];
  organism: string;
  sources?: EnrichmentSource[];
  pValueCutoff?: number;
  includeNetwork?: boolean;
  projectId?: string;
}

export type AnalysisStatus = "pending" | "running" | "completed" | "failed";

export interface PathwayAnalysisResult {
  id: string;
  status: AnalysisStatus;
  enrichment: EnrichmentResult[];
  nodes: PathwayNode[];
  edges: PathwayEdge[];
  drugTargets: DrugTarget[];
  hubGenes: HubGene[];
  aiSummary: string;
  errorMessage: string | null;
  createdAt: string;
}

export interface PathwayAnalysisSummary {
  id: string;
  status: AnalysisStatus;
  geneCount: number;
  organism: string;
  enrichmentCount: number;
  createdAt: string;
}

export const ORGANISMS = [
  { value: "homo_sapiens", label: "Homo sapiens (Human)" },
  { value: "mus_musculus", label: "Mus musculus (Mouse)" },
  { value: "rattus_norvegicus", label: "Rattus norvegicus (Rat)" },
  { value: "danio_rerio", label: "Danio rerio (Zebrafish)" },
  { value: "drosophila_melanogaster", label: "Drosophila melanogaster (Fruit fly)" },
  { value: "caenorhabditis_elegans", label: "Caenorhabditis elegans (Nematode)" },
  { value: "saccharomyces_cerevisiae", label: "Saccharomyces cerevisiae (Yeast)" },
];

export function usePathwayAnalyses(projectId?: string) {
  return useQuery({
    queryKey: ["pathway-analyses", projectId],
    queryFn: () => {
      const params = projectId ? `?project_id=${projectId}` : "";
      return apiClient.get<PathwayAnalysisSummary[]>(
        `/api/v1/pathways/analyses${params}`
      );
    },
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 5000;
      const hasRunning = data.some(
        (a) => a.status === "running" || a.status === "pending"
      );
      return hasRunning ? 3000 : false;
    },
  });
}

export function usePathwayAnalysis(analysisId: string) {
  return useQuery({
    queryKey: ["pathway-analysis", analysisId],
    queryFn: () =>
      apiClient.get<PathwayAnalysisResult>(
        `/api/v1/pathways/analyses/${analysisId}`
      ),
    enabled: !!analysisId,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 5000;
      if (data.status === "running" || data.status === "pending") return 2000;
      return false;
    },
  });
}

export function useSubmitPathwayAnalysis() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: PathwayAnalysisRequest) =>
      apiClient.post<PathwayAnalysisResult>(
        "/api/v1/pathways/analyses",
        data
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["pathway-analyses"],
      });
    },
  });
}

export function useExportPathwayGraph() {
  return useMutation({
    mutationFn: (params: { analysisId: string; format: "png" | "svg" }) =>
      apiClient.post<{ downloadUrl: string }>(
        `/api/v1/pathways/analyses/${params.analysisId}/export`,
        { format: params.format }
      ),
  });
}
