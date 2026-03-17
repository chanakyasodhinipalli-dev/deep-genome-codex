import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type FLJobStatus =
  | "created"
  | "recruiting"
  | "training"
  | "aggregating"
  | "completed"
  | "failed"
  | "cancelled";

export type AggregationStrategy =
  | "fedavg"
  | "fedprox"
  | "scaffold"
  | "fedadam"
  | "fedyogi";

export type ParticipantStatus =
  | "enrolled"
  | "active"
  | "training"
  | "submitted"
  | "withdrawn"
  | "failed";

export interface FLJob {
  id: string;
  name: string;
  description: string;
  projectId: string;
  modelType: string;
  modelArchitecture: string;
  aggregationStrategy: AggregationStrategy;
  totalRounds: number;
  currentRound: number;
  minParticipants: number;
  maxParticipants: number;
  participantCount: number;
  status: FLJobStatus;
  privacyMechanism: "dp" | "secure_aggregation" | "both" | "none";
  epsilonBudget: number;
  epsilonUsed: number;
  deltaBudget: number;
  deltaUsed: number;
  clipNorm: number;
  noiseSigma: number;
  learningRate: number;
  batchSize: number;
  localEpochs: number;
  convergenceThreshold: number;
  globalModelUrl: string | null;
  createdBy: string;
  createdAt: string;
  updatedAt: string;
  startedAt: string | null;
  completedAt: string | null;
}

export interface FLJobFilters {
  status?: FLJobStatus;
  projectId?: string;
  search?: string;
}

export interface FLParticipant {
  id: string;
  jobId: string;
  orgId: string;
  orgName: string;
  status: ParticipantStatus;
  datasetSize: number;
  roundsCompleted: number;
  lastHeartbeat: string | null;
  enrolledAt: string;
  withdrawnAt: string | null;
  contribution: number;
}

export interface ModelUpdate {
  id: string;
  jobId: string;
  participantId: string;
  round: number;
  metricsJson: {
    loss: number;
    accuracy: number;
    f1Score: number;
    samplesProcessed: number;
  };
  uploadedAt: string;
  accepted: boolean;
  rejectionReason: string | null;
}

export interface RoundHistory {
  round: number;
  startedAt: string;
  completedAt: string | null;
  participantsActive: number;
  updatesReceived: number;
  globalLoss: number;
  globalAccuracy: number;
  globalF1: number;
  aggregationTime: number;
}

export interface PrivacyBudget {
  mechanism: string;
  epsilonBudget: number;
  epsilonUsed: number;
  epsilonRemaining: number;
  deltaBudget: number;
  deltaUsed: number;
  deltaRemaining: number;
  estimatedRoundsRemaining: number;
  privacyGuarantee: string;
}

export interface FLMetricsSummary {
  jobId: string;
  currentRound: number;
  totalRounds: number;
  latestGlobalLoss: number;
  latestGlobalAccuracy: number;
  latestGlobalF1: number;
  convergenceRate: number;
  roundDurations: number[];
  lossHistory: { round: number; loss: number }[];
  accuracyHistory: { round: number; accuracy: number }[];
}

export function useFLJobs(filters?: FLJobFilters) {
  const params = new URLSearchParams();
  if (filters?.status) params.set("status", filters.status);
  if (filters?.projectId) params.set("project_id", filters.projectId);
  if (filters?.search) params.set("search", filters.search);
  const qs = params.toString();

  return useQuery({
    queryKey: ["fl-jobs", filters],
    queryFn: () =>
      apiClient.get<FLJob[]>(`/api/v1/federated-learning/jobs${qs ? `?${qs}` : ""}`),
  });
}

export function useFLJob(jobId: string | undefined) {
  return useQuery({
    queryKey: ["fl-job", jobId],
    queryFn: () =>
      apiClient.get<FLJob>(`/api/v1/federated-learning/jobs/${jobId}`),
    enabled: !!jobId,
    refetchInterval: 10000,
  });
}

export function useCreateFLJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      name: string;
      description: string;
      projectId: string;
      modelType: string;
      modelArchitecture: string;
      aggregationStrategy: AggregationStrategy;
      totalRounds: number;
      minParticipants: number;
      maxParticipants: number;
      privacyMechanism: "dp" | "secure_aggregation" | "both" | "none";
      epsilonBudget: number;
      deltaBudget: number;
      clipNorm: number;
      noiseSigma: number;
      learningRate: number;
      batchSize: number;
      localEpochs: number;
      convergenceThreshold: number;
    }) => apiClient.post<FLJob>("/api/v1/federated-learning/jobs", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["fl-jobs"] });
    },
  });
}

export function useStartFLJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (jobId: string) =>
      apiClient.post<FLJob>(`/api/v1/federated-learning/jobs/${jobId}/start`),
    onSuccess: (_data, jobId) => {
      queryClient.invalidateQueries({ queryKey: ["fl-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["fl-job", jobId] });
    },
  });
}

export function useCancelFLJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (jobId: string) =>
      apiClient.post<FLJob>(`/api/v1/federated-learning/jobs/${jobId}/cancel`),
    onSuccess: (_data, jobId) => {
      queryClient.invalidateQueries({ queryKey: ["fl-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["fl-job", jobId] });
    },
  });
}

export function useFLParticipants(jobId: string | undefined) {
  return useQuery({
    queryKey: ["fl-participants", jobId],
    queryFn: () =>
      apiClient.get<FLParticipant[]>(
        `/api/v1/federated-learning/jobs/${jobId}/participants`
      ),
    enabled: !!jobId,
    refetchInterval: 15000,
  });
}

export function useEnrollParticipant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      jobId,
      ...data
    }: {
      jobId: string;
      orgId: string;
      orgName: string;
      datasetSize: number;
    }) =>
      apiClient.post<FLParticipant>(
        `/api/v1/federated-learning/jobs/${jobId}/participants`,
        data
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["fl-participants", variables.jobId],
      });
      queryClient.invalidateQueries({
        queryKey: ["fl-job", variables.jobId],
      });
    },
  });
}

export function useWithdrawParticipant() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      jobId,
      participantId,
    }: {
      jobId: string;
      participantId: string;
    }) =>
      apiClient.delete(
        `/api/v1/federated-learning/jobs/${jobId}/participants/${participantId}`
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["fl-participants", variables.jobId],
      });
      queryClient.invalidateQueries({
        queryKey: ["fl-job", variables.jobId],
      });
    },
  });
}

export function useSubmitModelUpdate() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      jobId,
      ...data
    }: {
      jobId: string;
      participantId: string;
      round: number;
      metricsJson: {
        loss: number;
        accuracy: number;
        f1Score: number;
        samplesProcessed: number;
      };
      modelUpdateUrl: string;
    }) =>
      apiClient.post<ModelUpdate>(
        `/api/v1/federated-learning/jobs/${jobId}/updates`,
        data
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["fl-round-history", variables.jobId],
      });
      queryClient.invalidateQueries({
        queryKey: ["fl-metrics", variables.jobId],
      });
    },
  });
}

export function useAdvanceRound() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (jobId: string) =>
      apiClient.post<FLJob>(
        `/api/v1/federated-learning/jobs/${jobId}/advance-round`
      ),
    onSuccess: (_data, jobId) => {
      queryClient.invalidateQueries({ queryKey: ["fl-job", jobId] });
      queryClient.invalidateQueries({ queryKey: ["fl-round-history", jobId] });
      queryClient.invalidateQueries({ queryKey: ["fl-metrics", jobId] });
      queryClient.invalidateQueries({ queryKey: ["fl-privacy-budget", jobId] });
    },
  });
}

export function useGlobalModel(jobId: string | undefined) {
  return useQuery({
    queryKey: ["fl-global-model", jobId],
    queryFn: () =>
      apiClient.get<{ url: string; size: number; checksum: string; round: number }>(
        `/api/v1/federated-learning/jobs/${jobId}/global-model`
      ),
    enabled: !!jobId,
  });
}

export function usePrivacyBudget(jobId: string | undefined) {
  return useQuery({
    queryKey: ["fl-privacy-budget", jobId],
    queryFn: () =>
      apiClient.get<PrivacyBudget>(
        `/api/v1/federated-learning/jobs/${jobId}/privacy-budget`
      ),
    enabled: !!jobId,
    refetchInterval: 15000,
  });
}

export function useRoundHistory(jobId: string | undefined) {
  return useQuery({
    queryKey: ["fl-round-history", jobId],
    queryFn: () =>
      apiClient.get<RoundHistory[]>(
        `/api/v1/federated-learning/jobs/${jobId}/rounds`
      ),
    enabled: !!jobId,
    refetchInterval: 10000,
  });
}

export function useFLMetricsSummary(jobId: string | undefined) {
  return useQuery({
    queryKey: ["fl-metrics", jobId],
    queryFn: () =>
      apiClient.get<FLMetricsSummary>(
        `/api/v1/federated-learning/jobs/${jobId}/metrics`
      ),
    enabled: !!jobId,
    refetchInterval: 10000,
  });
}
