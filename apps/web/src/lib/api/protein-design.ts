import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type DesignJobStatus =
  | "pending"
  | "running"
  | "completed"
  | "failed";

export type DesignType =
  | "directed_evolution"
  | "de_novo"
  | "scaffold_based"
  | "motif_grafting";

export interface TargetProperties {
  stability: number;
  bindingAffinity: number;
  solubility: number;
  expressionLevel: number;
}

export interface DesignConstraints {
  minLength: number;
  maxLength: number;
  conservedRegions: { start: number; end: number; sequence: string }[];
  disallowedAminoAcids: string[];
}

export interface CandidateSequence {
  id: string;
  rank: number;
  sequence: string;
  length: number;
  stabilityScore: number;
  bindingAffinityScore: number;
  solubilityScore: number;
  overallScore: number;
  structureConfidence: number | null;
  structurePdbData: string | null;
  selected: boolean;
  validationStatus: "pending" | "passed" | "failed" | "not_validated";
}

export interface ValidationResult {
  candidateId: string;
  stabilityCheck: { passed: boolean; score: number; details: string };
  solubilityCheck: { passed: boolean; score: number; details: string };
  aggregationCheck: { passed: boolean; score: number; details: string };
  immunogenicityCheck: { passed: boolean; score: number; details: string };
  overallPassed: boolean;
}

export interface DesignJob {
  id: string;
  projectId: string | null;
  templateSequence: string;
  designType: DesignType;
  targetProperties: TargetProperties;
  constraints: DesignConstraints;
  status: DesignJobStatus;
  candidates: CandidateSequence[];
  validationResults: ValidationResult[];
  numCandidatesRequested: number;
  errorMessage: string | null;
  createdAt: string;
  completedAt: string | null;
}

export interface DesignJobSummary {
  id: string;
  designType: DesignType;
  status: DesignJobStatus;
  candidateCount: number;
  selectedCount: number;
  templateLength: number;
  createdAt: string;
}

export interface CreateDesignJobRequest {
  projectId?: string;
  templateSequence: string;
  designType: DesignType;
  targetProperties: TargetProperties;
  constraints: DesignConstraints;
  numCandidates: number;
}

export const DESIGN_TYPE_INFO: Record<
  DesignType,
  { label: string; description: string }
> = {
  directed_evolution: {
    label: "Directed Evolution",
    description:
      "Iteratively mutate a template sequence to optimize target properties using evolutionary algorithms.",
  },
  de_novo: {
    label: "De Novo Design",
    description:
      "Generate entirely new protein sequences from scratch based on desired structural and functional properties.",
  },
  scaffold_based: {
    label: "Scaffold-Based",
    description:
      "Design new proteins using an existing structural scaffold while modifying functional regions.",
  },
  motif_grafting: {
    label: "Motif Grafting",
    description:
      "Transplant functional motifs from one protein onto a stable scaffold structure.",
  },
};

export function useDesignJobs(projectId?: string) {
  return useQuery({
    queryKey: ["design-jobs", projectId],
    queryFn: () => {
      const params = projectId ? `?project_id=${projectId}` : "";
      return apiClient.get<DesignJobSummary[]>(
        `/api/v1/protein-design${params}`
      );
    },
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 5000;
      const hasRunning = data.some(
        (j) => j.status === "running" || j.status === "pending"
      );
      return hasRunning ? 5000 : false;
    },
  });
}

export function useDesignJob(jobId: string) {
  return useQuery({
    queryKey: ["design-job", jobId],
    queryFn: () =>
      apiClient.get<DesignJob>(`/api/v1/protein-design/${jobId}`),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 5000;
      if (data.status === "running" || data.status === "pending") return 3000;
      return false;
    },
  });
}

export function useCreateDesignJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: CreateDesignJobRequest) =>
      apiClient.post<DesignJob>("/api/v1/protein-design/generate", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["design-jobs"] });
    },
  });
}

export function useValidateCandidates() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      jobId,
      candidateIds,
    }: {
      jobId: string;
      candidateIds: string[];
    }) =>
      apiClient.post<ValidationResult[]>(
        `/api/v1/protein-design/${jobId}/validate`,
        { candidateIds }
      ),
    onSuccess: (_, { jobId }) => {
      queryClient.invalidateQueries({ queryKey: ["design-job", jobId] });
      queryClient.invalidateQueries({ queryKey: ["design-jobs"] });
    },
  });
}

export function useSelectCandidates() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      jobId,
      candidateIds,
      selected,
    }: {
      jobId: string;
      candidateIds: string[];
      selected: boolean;
    }) =>
      apiClient.post<void>(`/api/v1/protein-design/${jobId}/select`, {
        candidateIds,
        selected,
      }),
    onSuccess: (_, { jobId }) => {
      queryClient.invalidateQueries({ queryKey: ["design-job", jobId] });
      queryClient.invalidateQueries({ queryKey: ["design-jobs"] });
    },
  });
}
