import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type PlatformType =
  | "opentrons_ot2"
  | "opentrons_flex"
  | "hamilton_star"
  | "hamilton_vantage"
  | "tecan_evo"
  | "beckman_biomek"
  | "custom";

export type ExperimentStatus =
  | "draft"
  | "validated"
  | "submitted"
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export type ConnectivityStatus = "connected" | "disconnected" | "error" | "maintenance";

export interface Platform {
  id: string;
  type: PlatformType;
  name: string;
  description: string;
  location: string;
  status: ConnectivityStatus;
  firmwareVersion: string;
  lastSeenAt: string;
  capabilities: string[];
  maxPlateSlots: number;
  supportedPlateFormats: string[];
}

export interface ConnectivityCheck {
  platformType: PlatformType;
  reachable: boolean;
  latencyMs: number;
  apiVersion: string;
  statusMessage: string;
  checkedAt: string;
}

export interface ProtocolValidation {
  valid: boolean;
  warnings: string[];
  errors: string[];
  estimatedDuration: string;
  estimatedTipUsage: number;
  requiredLabware: string[];
  requiredModules: string[];
  stepCount: number;
}

export interface PlateWell {
  well: string;
  sampleId: string;
  sampleName: string;
  concentration: number | null;
  volume: number | null;
  metadata: Record<string, string>;
}

export interface PlateLayout {
  plateFormat: "96" | "384";
  wells: PlateWell[];
}

export interface SampleManifestEntry {
  sampleId: string;
  sampleName: string;
  sampleType: string;
  species: string;
  concentration: number;
  volume: number;
  storageLocation: string;
  metadata: Record<string, string>;
}

export interface Experiment {
  id: string;
  projectId: string;
  name: string;
  description: string;
  platformType: PlatformType;
  platformId: string;
  platformName: string;
  status: ExperimentStatus;
  protocolName: string;
  protocolVersion: string;
  protocolJson: Record<string, unknown>;
  plateLayout: PlateLayout;
  sampleManifest: SampleManifestEntry[];
  estimatedDuration: string;
  actualDuration: string | null;
  linkedAnalysisId: string | null;
  benchlingSyncStatus: "not_synced" | "syncing" | "synced" | "error" | null;
  benchlingEntryId: string | null;
  resultsSummary: Record<string, unknown> | null;
  resultsFileUrl: string | null;
  errorMessage: string | null;
  createdBy: string;
  createdAt: string;
  updatedAt: string;
  submittedAt: string | null;
  completedAt: string | null;
}

export interface ExperimentFilters {
  status?: ExperimentStatus;
  platformType?: PlatformType;
  search?: string;
}

export interface ExperimentResults {
  experimentId: string;
  completedAt: string;
  rawDataUrl: string;
  processedDataUrl: string | null;
  qcPassed: boolean;
  qcMetrics: {
    metric: string;
    value: number;
    threshold: number;
    passed: boolean;
  }[];
  summaryStatistics: Record<string, number>;
  sampleResults: {
    sampleId: string;
    sampleName: string;
    status: "success" | "failed" | "inconclusive";
    measurements: Record<string, number>;
  }[];
}

export interface ExperimentTimeline {
  experimentId: string;
  events: {
    timestamp: string;
    event: string;
    detail: string;
    level: "info" | "warning" | "error";
  }[];
}

export function usePlatforms() {
  return useQuery({
    queryKey: ["wetlab-platforms"],
    queryFn: () =>
      apiClient.get<Platform[]>("/api/v1/wetlab/platforms"),
    refetchInterval: 30000,
  });
}

export function useCheckConnectivity() {
  return useMutation({
    mutationFn: (platformType: PlatformType) =>
      apiClient.post<ConnectivityCheck>(
        `/api/v1/wetlab/platforms/${platformType}/check`
      ),
  });
}

export function useValidateProtocol() {
  return useMutation({
    mutationFn: (data: {
      platformType: PlatformType;
      protocolJson: Record<string, unknown>;
      plateFormat: "96" | "384";
    }) =>
      apiClient.post<ProtocolValidation>(
        "/api/v1/wetlab/protocols/validate",
        data
      ),
  });
}

export function useCreateExperiment() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      projectId: string;
      name: string;
      description: string;
      platformId: string;
      protocolName: string;
      protocolVersion: string;
      protocolJson: Record<string, unknown>;
      plateLayout: PlateLayout;
      sampleManifest: SampleManifestEntry[];
    }) => apiClient.post<Experiment>("/api/v1/wetlab/experiments", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["wetlab-experiments"] });
    },
  });
}

export function useExperiments(projectId: string, filters?: ExperimentFilters) {
  const params = new URLSearchParams();
  params.set("project_id", projectId);
  if (filters?.status) params.set("status", filters.status);
  if (filters?.platformType) params.set("platform_type", filters.platformType);
  if (filters?.search) params.set("search", filters.search);
  const qs = params.toString();

  return useQuery({
    queryKey: ["wetlab-experiments", projectId, filters],
    queryFn: () =>
      apiClient.get<Experiment[]>(`/api/v1/wetlab/experiments?${qs}`),
    enabled: !!projectId,
  });
}

export function useExperiment(experimentId: string | undefined) {
  return useQuery({
    queryKey: ["wetlab-experiment", experimentId],
    queryFn: () =>
      apiClient.get<Experiment>(
        `/api/v1/wetlab/experiments/${experimentId}`
      ),
    enabled: !!experimentId,
    refetchInterval: 10000,
  });
}

export function useSubmitExperiment() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (experimentId: string) =>
      apiClient.post<Experiment>(
        `/api/v1/wetlab/experiments/${experimentId}/submit`
      ),
    onSuccess: (_data, experimentId) => {
      queryClient.invalidateQueries({ queryKey: ["wetlab-experiments"] });
      queryClient.invalidateQueries({
        queryKey: ["wetlab-experiment", experimentId],
      });
    },
  });
}

export function useCancelExperiment() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (experimentId: string) =>
      apiClient.post<Experiment>(
        `/api/v1/wetlab/experiments/${experimentId}/cancel`
      ),
    onSuccess: (_data, experimentId) => {
      queryClient.invalidateQueries({ queryKey: ["wetlab-experiments"] });
      queryClient.invalidateQueries({
        queryKey: ["wetlab-experiment", experimentId],
      });
    },
  });
}

export function useExperimentStatus(experimentId: string | undefined) {
  return useQuery({
    queryKey: ["wetlab-experiment-timeline", experimentId],
    queryFn: () =>
      apiClient.get<ExperimentTimeline>(
        `/api/v1/wetlab/experiments/${experimentId}/timeline`
      ),
    enabled: !!experimentId,
    refetchInterval: 10000,
  });
}

export function useExperimentResults(experimentId: string | undefined) {
  return useQuery({
    queryKey: ["wetlab-experiment-results", experimentId],
    queryFn: () =>
      apiClient.get<ExperimentResults>(
        `/api/v1/wetlab/experiments/${experimentId}/results`
      ),
    enabled: !!experimentId,
  });
}

export function useLinkAnalysis() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      experimentId,
      analysisId,
    }: {
      experimentId: string;
      analysisId: string;
    }) =>
      apiClient.post<Experiment>(
        `/api/v1/wetlab/experiments/${experimentId}/link-analysis`,
        { analysisId }
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["wetlab-experiment", variables.experimentId],
      });
    },
  });
}

export function useSyncToBenchling() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (experimentId: string) =>
      apiClient.post<Experiment>(
        `/api/v1/wetlab/experiments/${experimentId}/sync-benchling`
      ),
    onSuccess: (_data, experimentId) => {
      queryClient.invalidateQueries({
        queryKey: ["wetlab-experiment", experimentId],
      });
    },
  });
}
