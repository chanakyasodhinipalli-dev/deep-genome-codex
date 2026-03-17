import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type AnalysisStatus = "pending" | "running" | "completed" | "failed";

export type Evo2AnalysisMode = "analyze" | "generate";

export interface Evo2AnalysisResult {
  predictions: {
    position: number;
    wildtype: string;
    scores: Record<string, number>;
    annotation: string | null;
  }[];
  overallScore: number;
  functionalRegions: {
    start: number;
    end: number;
    type: string;
    confidence: number;
  }[];
  summary: string;
}

export interface Evo2GenerateResult {
  generatedSequence: string;
  length: number;
  gcContent: number;
  qualityScore: number;
  motifs: { name: string; position: number; sequence: string }[];
  summary: string;
}

export interface Evo2Analysis {
  id: string;
  mode: Evo2AnalysisMode;
  inputSequence: string;
  status: AnalysisStatus;
  analysisResult: Evo2AnalysisResult | null;
  generateResult: Evo2GenerateResult | null;
  errorMessage: string | null;
  createdAt: string;
  completedAt: string | null;
}

export interface ComparativeAlignment {
  referenceRegion: { start: number; end: number; chromosome: string };
  queryRegion: { start: number; end: number; chromosome: string };
  identity: number;
  alignmentLength: number;
  type: "syntenic" | "inversion" | "translocation" | "duplication";
}

export interface PhylogeneticNode {
  name: string;
  branchLength: number;
  children: PhylogeneticNode[];
  bootstrapSupport: number | null;
}

export interface ComparativeJob {
  id: string;
  referenceGenome: string;
  queryGenomes: string[];
  status: AnalysisStatus;
  alignments: ComparativeAlignment[];
  phylogeneticTree: PhylogeneticNode | null;
  conservedRegions: {
    chromosome: string;
    start: number;
    end: number;
    conservationScore: number;
    annotation: string | null;
  }[];
  summary: string | null;
  errorMessage: string | null;
  createdAt: string;
  completedAt: string | null;
}

export type OmicsDataType = "genomics" | "transcriptomics" | "proteomics" | "metabolomics" | "epigenomics";

export type IntegrationMethod =
  | "correlation"
  | "factor_analysis"
  | "network_inference"
  | "pathway_enrichment";

export interface MultiOmicsCorrelation {
  feature1: string;
  feature1Type: OmicsDataType;
  feature2: string;
  feature2Type: OmicsDataType;
  correlation: number;
  pValue: number;
  significance: "high" | "medium" | "low";
}

export interface MultiOmicsJob {
  id: string;
  dataTypes: OmicsDataType[];
  datasetIds: string[];
  integrationMethod: IntegrationMethod;
  status: AnalysisStatus;
  correlations: MultiOmicsCorrelation[];
  keyFindings: {
    title: string;
    description: string;
    confidence: number;
    relatedFeatures: string[];
  }[];
  enrichedPathways: {
    pathwayId: string;
    name: string;
    pValue: number;
    enrichmentScore: number;
    involvedOmicsTypes: OmicsDataType[];
  }[];
  summary: string | null;
  errorMessage: string | null;
  createdAt: string;
  completedAt: string | null;
}

export function useEvo2Analyze() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: { sequence: string; analysisTypes?: string[] }) =>
      apiClient.post<Evo2Analysis>("/api/v1/genomics/evo2/analyze", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["evo2-analyses"] });
    },
  });
}

export function useEvo2Generate() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      promptSequence?: string;
      length: number;
      gcContent?: number;
      constraints?: Record<string, unknown>;
    }) =>
      apiClient.post<Evo2Analysis>("/api/v1/genomics/evo2/generate", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["evo2-analyses"] });
    },
  });
}

export function useComparativeJob(jobId: string) {
  return useQuery({
    queryKey: ["comparative-job", jobId],
    queryFn: () =>
      apiClient.get<ComparativeJob>(`/api/v1/genomics/comparative/${jobId}`),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return false;
      if (data.status === "running" || data.status === "pending") return 5000;
      return false;
    },
  });
}

export function useCreateComparativeJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      referenceGenome: string;
      queryGenomes: string[];
      analysisOptions?: Record<string, unknown>;
    }) =>
      apiClient.post<ComparativeJob>("/api/v1/genomics/comparative", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["comparative-jobs"] });
    },
  });
}

export function useMultiOmicsJob(jobId: string) {
  return useQuery({
    queryKey: ["multi-omics-job", jobId],
    queryFn: () =>
      apiClient.get<MultiOmicsJob>(`/api/v1/genomics/multi-omics/${jobId}`),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return false;
      if (data.status === "running" || data.status === "pending") return 5000;
      return false;
    },
  });
}

export function useCreateMultiOmicsJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      dataTypes: OmicsDataType[];
      datasetIds: string[];
      integrationMethod: IntegrationMethod;
      options?: Record<string, unknown>;
    }) =>
      apiClient.post<MultiOmicsJob>("/api/v1/genomics/multi-omics", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["multi-omics-jobs"] });
    },
  });
}
