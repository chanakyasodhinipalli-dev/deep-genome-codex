/**
 * React Query hooks for PLG analytics tracking and dashboards.
 */

import { useQuery, useMutation } from "@tanstack/react-query";
import { apiClient } from "./client";
import type {
  PLGEvent,
  FunnelResponse,
  CohortResponse,
  ActivationResponse,
  PLGOverview,
} from "@deep-genome-codex/shared-types";

export function useTrackEvent() {
  return useMutation<void, Error, PLGEvent>({
    mutationFn: (event) =>
      apiClient.post<void>("/api/v1/analytics/events", event),
  });
}

export function useFunnelMetrics() {
  return useQuery<FunnelResponse>({
    queryKey: ["funnel-metrics"],
    queryFn: () => apiClient.get<FunnelResponse>("/api/v1/analytics/funnel"),
  });
}

export function useCohortData() {
  return useQuery<CohortResponse>({
    queryKey: ["cohort-data"],
    queryFn: () => apiClient.get<CohortResponse>("/api/v1/analytics/cohorts"),
  });
}

export function useActivationMetrics() {
  return useQuery<ActivationResponse>({
    queryKey: ["activation-metrics"],
    queryFn: () =>
      apiClient.get<ActivationResponse>("/api/v1/analytics/activation"),
  });
}

export function usePLGOverview() {
  return useQuery<PLGOverview>({
    queryKey: ["plg-overview"],
    queryFn: () => apiClient.get<PLGOverview>("/api/v1/analytics/overview"),
    refetchInterval: 60 * 1000,
  });
}
