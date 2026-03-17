import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export interface Dataset {
  id: string;
  name: string;
  description: string;
  format: "fasta" | "fastq" | "vcf" | "csv" | "tsv" | "bam" | "bed" | "gff";
  size: number;
  status: "uploading" | "processing" | "ready" | "error";
  projectId: string;
  createdAt: string;
  updatedAt: string;
  recordCount?: number;
  errorMessage?: string;
}

export interface CreateDatasetRequest {
  name: string;
  description: string;
  format: string;
  projectId: string;
  fileName: string;
  fileSize: number;
}

export interface CreateDatasetResponse {
  dataset: Dataset;
  uploadUrl: string;
}

export function useDatasets(projectId?: string) {
  return useQuery({
    queryKey: ["datasets", { projectId }],
    queryFn: () => {
      const params = projectId ? `?projectId=${projectId}` : "";
      return apiClient.get<Dataset[]>(`/api/v1/datasets${params}`);
    },
    staleTime: 30 * 1000,
  });
}

export function useDataset(id: string) {
  return useQuery({
    queryKey: ["dataset", id],
    queryFn: () => apiClient.get<Dataset>(`/api/v1/datasets/${id}`),
    enabled: !!id,
  });
}

export function useUploadDataset() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (data: CreateDatasetRequest) => {
      const response = await apiClient.post<CreateDatasetResponse>(
        "/api/v1/datasets",
        data
      );
      return response;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["datasets"] });
    },
  });
}

export function useDeleteDataset() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (id: string) => {
      await apiClient.delete(`/api/v1/datasets/${id}`);
      return id;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["datasets"] });
    },
  });
}
