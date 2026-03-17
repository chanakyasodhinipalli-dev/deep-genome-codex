import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type StructurePredictionModel = "chai-1" | "boltz-2" | "esmfold";

export type PredictionStatus =
  | "pending"
  | "running"
  | "completed"
  | "failed";

export interface StructurePredictionRequest {
  sequences: string[];
  ligands?: string[];
  model: StructurePredictionModel;
  projectId?: string;
}

export interface StructureAnnotation {
  id: string;
  type: "binding_site" | "variant_hotspot" | "domain_boundary" | "active_site" | "mutation";
  residueRange: [number, number];
  label: string;
  color: string;
  description?: string;
  confidence?: number;
}

export interface QualityMetrics {
  meanPlddt: number;
  percentHighConfidence: number;
  clashScore?: number;
}

export interface StructurePrediction {
  id: string;
  projectId: string | null;
  sequences: string[];
  ligands: string[];
  model: StructurePredictionModel;
  status: PredictionStatus;
  pdbData: string | null;
  confidence: number | null;
  plddt: number[];
  pae: number[][] | null;
  qualityMetrics: QualityMetrics | null;
  annotations: StructureAnnotation[];
  errorMessage: string | null;
  createdAt: string;
  completedAt: string | null;
}

export interface StructurePredictionSummary {
  id: string;
  model: StructurePredictionModel;
  status: PredictionStatus;
  confidence: number | null;
  sequenceCount: number;
  createdAt: string;
}

export const MODEL_INFO: Record<
  StructurePredictionModel,
  { label: string; description: string; speed: string; accuracy: string }
> = {
  "chai-1": {
    label: "Chai-1",
    description:
      "Multi-chain complex prediction with ligand docking. Best for protein-ligand and protein-protein complexes.",
    speed: "Moderate",
    accuracy: "High",
  },
  "boltz-2": {
    label: "Boltz-2",
    description:
      "State-of-the-art biomolecular structure prediction. Excellent for novel folds and complexes.",
    speed: "Slow",
    accuracy: "Very High",
  },
  esmfold: {
    label: "ESMFold",
    description:
      "Ultra-fast single-sequence prediction using protein language models. Great for rapid screening.",
    speed: "Very Fast",
    accuracy: "Good",
  },
};

export function useStructurePredictions(projectId?: string) {
  return useQuery({
    queryKey: ["structure-predictions", projectId],
    queryFn: () => {
      const params = projectId ? `?project_id=${projectId}` : "";
      return apiClient.get<StructurePredictionSummary[]>(
        `/api/v1/structures/predictions${params}`
      );
    },
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 5000;
      const hasRunning = data.some(
        (p) => p.status === "running" || p.status === "pending"
      );
      return hasRunning ? 3000 : false;
    },
  });
}

export function useStructurePrediction(predictionId: string) {
  return useQuery({
    queryKey: ["structure-prediction", predictionId],
    queryFn: () =>
      apiClient.get<StructurePrediction>(
        `/api/v1/structures/predictions/${predictionId}`
      ),
    enabled: !!predictionId,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 5000;
      if (data.status === "running" || data.status === "pending") return 2000;
      return false;
    },
  });
}

export function useSubmitPrediction() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: StructurePredictionRequest) =>
      apiClient.post<StructurePrediction>(
        "/api/v1/structures/predictions",
        data
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["structure-predictions"],
      });
    },
  });
}

export function useDeletePrediction() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (predictionId: string) =>
      apiClient.delete<void>(
        `/api/v1/structures/predictions/${predictionId}`
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["structure-predictions"],
      });
    },
  });
}
