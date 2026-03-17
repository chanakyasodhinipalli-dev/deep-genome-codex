import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type FinetuneJobStatus =
  | "created"
  | "validating"
  | "queued"
  | "training"
  | "evaluating"
  | "completed"
  | "failed"
  | "cancelled";

export type DeploymentStatus =
  | "not_deployed"
  | "deploying"
  | "active"
  | "scaling"
  | "failed"
  | "terminated";

export interface BaseModel {
  id: string;
  name: string;
  description: string;
  architecture: string;
  parameterCount: string;
  modality: "protein" | "dna" | "rna" | "single_cell" | "multimodal";
  pretrainedOn: string;
  supportedTasks: string[];
  maxSequenceLength: number;
  gpuMemoryRequired: string;
  licenseName: string;
  version: string;
}

export interface DatasetValidation {
  valid: boolean;
  totalSamples: number;
  trainSamples: number;
  valSamples: number;
  testSamples: number;
  avgSequenceLength: number;
  maxSequenceLength: number;
  labelDistribution: Record<string, number>;
  warnings: string[];
  errors: string[];
}

export interface CostEstimate {
  baseModelId: string;
  estimatedGpuHours: number;
  estimatedCostUsd: number;
  gpuType: string;
  gpuCount: number;
  estimatedTrainingTime: string;
  estimatedEpochs: number;
  breakdown: {
    compute: number;
    storage: number;
    networking: number;
  };
}

export interface FinetuneJob {
  id: string;
  name: string;
  description: string;
  projectId: string;
  baseModelId: string;
  baseModelName: string;
  status: FinetuneJobStatus;
  task: string;
  datasetUrl: string;
  datasetSize: number;
  hyperparameters: {
    learningRate: number;
    batchSize: number;
    epochs: number;
    warmupSteps: number;
    weightDecay: number;
    loraRank: number | null;
    loraAlpha: number | null;
    gradientAccumulationSteps: number;
    fp16: boolean;
    maxSequenceLength: number;
  };
  gpuType: string;
  gpuCount: number;
  currentEpoch: number;
  totalEpochs: number;
  currentStep: number;
  totalSteps: number;
  trainLoss: number | null;
  valLoss: number | null;
  bestValLoss: number | null;
  estimatedTimeRemaining: string | null;
  modelUrl: string | null;
  deploymentStatus: DeploymentStatus;
  deploymentEndpoint: string | null;
  costUsd: number;
  createdBy: string;
  createdAt: string;
  updatedAt: string;
  startedAt: string | null;
  completedAt: string | null;
}

export interface FinetuneJobFilters {
  status?: FinetuneJobStatus;
  projectId?: string;
  baseModelId?: string;
  search?: string;
}

export interface TrainingMetrics {
  jobId: string;
  currentEpoch: number;
  currentStep: number;
  trainLossHistory: { step: number; epoch: number; loss: number }[];
  valLossHistory: { step: number; epoch: number; loss: number }[];
  learningRateHistory: { step: number; lr: number }[];
  trainAccuracyHistory: { step: number; epoch: number; accuracy: number }[];
  valAccuracyHistory: { step: number; epoch: number; accuracy: number }[];
  gpuUtilization: number;
  gpuMemoryUsed: string;
  throughputSamplesPerSec: number;
}

export interface EvaluationResults {
  jobId: string;
  testLoss: number;
  testAccuracy: number;
  testF1: number;
  testPrecision: number;
  testRecall: number;
  testAuroc: number;
  confusionMatrix: {
    labels: string[];
    matrix: number[][];
  };
  perClassMetrics: {
    label: string;
    precision: number;
    recall: number;
    f1: number;
    support: number;
  }[];
  rocCurveData: {
    label: string;
    fpr: number[];
    tpr: number[];
    auc: number;
  }[];
  samplePredictions: {
    input: string;
    trueLabel: string;
    predictedLabel: string;
    confidence: number;
  }[];
}

export interface DeploymentConfig {
  instanceType: string;
  minReplicas: number;
  maxReplicas: number;
  targetConcurrency: number;
  autoscaleMetric: "cpu" | "gpu" | "requests";
}

export function useBaseModels() {
  return useQuery({
    queryKey: ["finetune-base-models"],
    queryFn: () =>
      apiClient.get<BaseModel[]>("/api/v1/finetuning/base-models"),
  });
}

export function useValidateDataset() {
  return useMutation({
    mutationFn: (data: {
      datasetUrl: string;
      baseModelId: string;
      task: string;
    }) =>
      apiClient.post<DatasetValidation>(
        "/api/v1/finetuning/validate-dataset",
        data
      ),
  });
}

export function useEstimateCost() {
  return useMutation({
    mutationFn: (data: {
      baseModelId: string;
      datasetSize: number;
      epochs: number;
      batchSize: number;
      gpuType: string;
      gpuCount: number;
      loraEnabled: boolean;
    }) =>
      apiClient.post<CostEstimate>("/api/v1/finetuning/estimate-cost", data),
  });
}

export function useFinetuneJobs(filters?: FinetuneJobFilters) {
  const params = new URLSearchParams();
  if (filters?.status) params.set("status", filters.status);
  if (filters?.projectId) params.set("project_id", filters.projectId);
  if (filters?.baseModelId) params.set("base_model_id", filters.baseModelId);
  if (filters?.search) params.set("search", filters.search);
  const qs = params.toString();

  return useQuery({
    queryKey: ["finetune-jobs", filters],
    queryFn: () =>
      apiClient.get<FinetuneJob[]>(
        `/api/v1/finetuning/jobs${qs ? `?${qs}` : ""}`
      ),
  });
}

export function useFinetuneJob(jobId: string | undefined) {
  return useQuery({
    queryKey: ["finetune-job", jobId],
    queryFn: () =>
      apiClient.get<FinetuneJob>(`/api/v1/finetuning/jobs/${jobId}`),
    enabled: !!jobId,
    refetchInterval: 10000,
  });
}

export function useCreateFinetuneJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      name: string;
      description: string;
      projectId: string;
      baseModelId: string;
      task: string;
      datasetUrl: string;
      hyperparameters: {
        learningRate: number;
        batchSize: number;
        epochs: number;
        warmupSteps: number;
        weightDecay: number;
        loraRank: number | null;
        loraAlpha: number | null;
        gradientAccumulationSteps: number;
        fp16: boolean;
        maxSequenceLength: number;
      };
      gpuType: string;
      gpuCount: number;
    }) => apiClient.post<FinetuneJob>("/api/v1/finetuning/jobs", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["finetune-jobs"] });
    },
  });
}

export function useStartFinetuneJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (jobId: string) =>
      apiClient.post<FinetuneJob>(`/api/v1/finetuning/jobs/${jobId}/start`),
    onSuccess: (_data, jobId) => {
      queryClient.invalidateQueries({ queryKey: ["finetune-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["finetune-job", jobId] });
    },
  });
}

export function useCancelFinetuneJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (jobId: string) =>
      apiClient.post<FinetuneJob>(`/api/v1/finetuning/jobs/${jobId}/cancel`),
    onSuccess: (_data, jobId) => {
      queryClient.invalidateQueries({ queryKey: ["finetune-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["finetune-job", jobId] });
    },
  });
}

export function useTrainingMetrics(jobId: string | undefined) {
  return useQuery({
    queryKey: ["finetune-metrics", jobId],
    queryFn: () =>
      apiClient.get<TrainingMetrics>(
        `/api/v1/finetuning/jobs/${jobId}/metrics`
      ),
    enabled: !!jobId,
    refetchInterval: 5000,
  });
}

export function useEvaluationResults(jobId: string | undefined) {
  return useQuery({
    queryKey: ["finetune-eval", jobId],
    queryFn: () =>
      apiClient.get<EvaluationResults>(
        `/api/v1/finetuning/jobs/${jobId}/evaluation`
      ),
    enabled: !!jobId,
  });
}

export function useDeployModel() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      jobId,
      ...config
    }: DeploymentConfig & { jobId: string }) =>
      apiClient.post<FinetuneJob>(
        `/api/v1/finetuning/jobs/${jobId}/deploy`,
        config
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["finetune-job", variables.jobId],
      });
      queryClient.invalidateQueries({ queryKey: ["finetune-jobs"] });
    },
  });
}

export function useDeleteFinetuneJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (jobId: string) =>
      apiClient.delete(`/api/v1/finetuning/jobs/${jobId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["finetune-jobs"] });
    },
  });
}

export function useDownloadModel(jobId: string | undefined) {
  return useQuery({
    queryKey: ["finetune-download", jobId],
    queryFn: () =>
      apiClient.get<{ url: string; size: number; checksum: string; expiresAt: string }>(
        `/api/v1/finetuning/jobs/${jobId}/download`
      ),
    enabled: false,
  });
}
