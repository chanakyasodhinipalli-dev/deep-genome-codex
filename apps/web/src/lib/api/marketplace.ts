import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type APIKeyStatus = "active" | "revoked" | "expired";

export interface APIKey {
  id: string;
  name: string;
  prefix: string;
  scopes: string[];
  status: APIKeyStatus;
  lastUsedAt: string | null;
  expiresAt: string | null;
  createdAt: string;
  createdBy: string;
}

export interface APIKeyCreateResponse {
  id: string;
  name: string;
  key: string;
  prefix: string;
  scopes: string[];
  expiresAt: string | null;
  createdAt: string;
}

export type WebhookEvent =
  | "analysis.completed"
  | "analysis.failed"
  | "pipeline.completed"
  | "pipeline.failed"
  | "dataset.uploaded"
  | "dataset.deleted"
  | "project.created"
  | "project.deleted"
  | "report.generated";

export interface Webhook {
  id: string;
  url: string;
  events: WebhookEvent[];
  secret: string;
  isActive: boolean;
  description: string;
  lastDeliveryAt: string | null;
  lastDeliveryStatus: number | null;
  createdAt: string;
  updatedAt: string;
}

export interface WebhookDelivery {
  id: string;
  webhookId: string;
  event: WebhookEvent;
  url: string;
  requestHeaders: Record<string, string>;
  requestBody: string;
  responseStatus: number | null;
  responseBody: string | null;
  duration: number | null;
  success: boolean;
  attemptNumber: number;
  createdAt: string;
}

export const AVAILABLE_SCOPES = [
  { value: "projects:read", label: "Read Projects" },
  { value: "projects:write", label: "Write Projects" },
  { value: "datasets:read", label: "Read Datasets" },
  { value: "datasets:write", label: "Write Datasets" },
  { value: "analyses:read", label: "Read Analyses" },
  { value: "analyses:write", label: "Write Analyses" },
  { value: "pipelines:read", label: "Read Pipelines" },
  { value: "pipelines:write", label: "Write Pipelines" },
  { value: "reports:read", label: "Read Reports" },
  { value: "reports:write", label: "Write Reports" },
] as const;

export const WEBHOOK_EVENTS: { value: WebhookEvent; label: string }[] = [
  { value: "analysis.completed", label: "Analysis Completed" },
  { value: "analysis.failed", label: "Analysis Failed" },
  { value: "pipeline.completed", label: "Pipeline Completed" },
  { value: "pipeline.failed", label: "Pipeline Failed" },
  { value: "dataset.uploaded", label: "Dataset Uploaded" },
  { value: "dataset.deleted", label: "Dataset Deleted" },
  { value: "project.created", label: "Project Created" },
  { value: "project.deleted", label: "Project Deleted" },
  { value: "report.generated", label: "Report Generated" },
];

export function useAPIKeys() {
  return useQuery({
    queryKey: ["api-keys"],
    queryFn: () =>
      apiClient.get<APIKey[]>("/api/v1/marketplace/api-keys"),
  });
}

export function useCreateAPIKey() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      name: string;
      scopes: string[];
      expiresInDays?: number;
    }) =>
      apiClient.post<APIKeyCreateResponse>(
        "/api/v1/marketplace/api-keys",
        data
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
    },
  });
}

export function useRevokeAPIKey() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) =>
      apiClient.delete<void>(`/api/v1/marketplace/api-keys/${id}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
    },
  });
}

export function useRotateAPIKey() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) =>
      apiClient.post<APIKeyCreateResponse>(
        `/api/v1/marketplace/api-keys/${id}/rotate`
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
    },
  });
}

export function useWebhooks() {
  return useQuery({
    queryKey: ["webhooks"],
    queryFn: () =>
      apiClient.get<Webhook[]>("/api/v1/marketplace/webhooks"),
  });
}

export function useCreateWebhook() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      url: string;
      events: WebhookEvent[];
      description: string;
    }) =>
      apiClient.post<Webhook>("/api/v1/marketplace/webhooks", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["webhooks"] });
    },
  });
}

export function useUpdateWebhook() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      ...data
    }: {
      id: string;
      url?: string;
      events?: WebhookEvent[];
      description?: string;
      isActive?: boolean;
    }) =>
      apiClient.put<Webhook>(
        `/api/v1/marketplace/webhooks/${id}`,
        data
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["webhooks"] });
    },
  });
}

export function useDeleteWebhook() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) =>
      apiClient.delete<void>(`/api/v1/marketplace/webhooks/${id}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["webhooks"] });
    },
  });
}

export function useTestWebhook() {
  return useMutation({
    mutationFn: (id: string) =>
      apiClient.post<{ success: boolean; statusCode: number; responseTime: number }>(
        `/api/v1/marketplace/webhooks/${id}/test`
      ),
  });
}

export function useWebhookDeliveries(webhookId: string) {
  return useQuery({
    queryKey: ["webhook-deliveries", webhookId],
    queryFn: () =>
      apiClient.get<WebhookDelivery[]>(
        `/api/v1/marketplace/webhooks/${webhookId}/deliveries`
      ),
    enabled: !!webhookId,
  });
}
