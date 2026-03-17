import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type PipelineRunStatus =
  | "submitted"
  | "queued"
  | "running"
  | "succeeded"
  | "failed"
  | "cancelled";

export interface PipelineParameter {
  name: string;
  type: "string" | "number" | "boolean" | "select";
  label: string;
  description: string;
  default?: string | number | boolean;
  required: boolean;
  options?: string[];
}

export interface Pipeline {
  id: string;
  name: string;
  slug: string;
  description: string;
  category: string;
  version: string;
  engine: "nextflow" | "snakemake" | "cwl";
  parameters: PipelineParameter[];
  estimatedDuration: string;
  gpuRequired: boolean;
  createdAt: string;
}

export interface PipelineRunTask {
  name: string;
  status: PipelineRunStatus;
  startedAt: string | null;
  completedAt: string | null;
  exitCode: number | null;
  cpuUsage: number | null;
  memoryUsageMb: number | null;
}

export interface PipelineRunOutput {
  name: string;
  path: string;
  size: number;
  type: string;
}

export interface PipelineRun {
  id: string;
  pipelineId: string;
  pipelineName: string;
  projectId: string | null;
  status: PipelineRunStatus;
  parameters: Record<string, unknown>;
  tasks: PipelineRunTask[];
  outputs: PipelineRunOutput[];
  totalTasks: number;
  completedTasks: number;
  failedTasks: number;
  duration: number | null;
  cpuHours: number | null;
  peakMemoryGb: number | null;
  errorMessage: string | null;
  submittedAt: string;
  startedAt: string | null;
  completedAt: string | null;
}

export interface PipelineRunSummary {
  id: string;
  pipelineId: string;
  pipelineName: string;
  status: PipelineRunStatus;
  totalTasks: number;
  completedTasks: number;
  duration: number | null;
  submittedAt: string;
}

export interface SubmitPipelineRequest {
  pipelineId: string;
  projectId?: string;
  parameters: Record<string, unknown>;
}

export function usePipelines() {
  return useQuery({
    queryKey: ["pipelines"],
    queryFn: () => apiClient.get<Pipeline[]>("/api/v1/pipelines"),
    staleTime: 60 * 1000,
  });
}

export function usePipelineRuns(projectId?: string) {
  return useQuery({
    queryKey: ["pipeline-runs", projectId],
    queryFn: () => {
      const params = projectId ? `?project_id=${projectId}` : "";
      return apiClient.get<PipelineRunSummary[]>(
        `/api/v1/pipelines/runs${params}`
      );
    },
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 5000;
      const hasActive = data.some(
        (r) =>
          r.status === "running" ||
          r.status === "submitted" ||
          r.status === "queued"
      );
      return hasActive ? 5000 : false;
    },
  });
}

export function usePipelineRun(runId: string) {
  return useQuery({
    queryKey: ["pipeline-run", runId],
    queryFn: () =>
      apiClient.get<PipelineRun>(`/api/v1/pipelines/runs/${runId}`),
    enabled: !!runId,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 5000;
      if (
        data.status === "running" ||
        data.status === "submitted" ||
        data.status === "queued"
      )
        return 3000;
      return false;
    },
  });
}

export function useSubmitPipeline() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: SubmitPipelineRequest) =>
      apiClient.post<PipelineRun>("/api/v1/pipelines/run", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["pipeline-runs"] });
    },
  });
}

export function useCancelPipelineRun() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) =>
      apiClient.post<void>(`/api/v1/pipelines/runs/${id}/cancel`),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: ["pipeline-runs"] });
      queryClient.invalidateQueries({ queryKey: ["pipeline-run", id] });
    },
  });
}
