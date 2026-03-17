/**
 * Audit log API client for querying and displaying audit trails.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "./client";

export interface AuditLogEntry {
  id: string;
  org_id: string;
  user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  category: string;
  outcome: string;
  risk_level: string;
  ip_address: string | null;
  user_agent: string | null;
  details: Record<string, unknown>;
  duration_ms: number | null;
  created_at: string;
}

export interface AuditLogResponse {
  items: AuditLogEntry[];
  total: number;
  page: number;
  page_size: number;
  has_more: boolean;
}

export interface AuditSummary {
  total_events: number;
  failed_events: number;
  by_category: Record<string, number>;
  by_risk_level: Record<string, number>;
  period_hours: number;
}

export interface AuditLogFilters {
  category?: string;
  risk_level?: string;
  user_id?: string;
  resource_type?: string;
  action?: string;
  start_date?: string;
  end_date?: string;
  page?: number;
  page_size?: number;
}

export function useAuditLogs(filters: AuditLogFilters = {}) {
  const params = new URLSearchParams();
  if (filters.category) params.set("category", filters.category);
  if (filters.risk_level) params.set("risk_level", filters.risk_level);
  if (filters.user_id) params.set("user_id", filters.user_id);
  if (filters.resource_type) params.set("resource_type", filters.resource_type);
  if (filters.action) params.set("action", filters.action);
  if (filters.start_date) params.set("start_date", filters.start_date);
  if (filters.end_date) params.set("end_date", filters.end_date);
  if (filters.page) params.set("page", String(filters.page));
  if (filters.page_size) params.set("page_size", String(filters.page_size));

  const queryString = params.toString();
  const url = `/api/v1/audit/logs${queryString ? `?${queryString}` : ""}`;

  return useQuery<AuditLogResponse>({
    queryKey: ["audit-logs", filters],
    queryFn: () => apiClient.get<AuditLogResponse>(url),
  });
}

export function useAuditSummary() {
  return useQuery<AuditSummary>({
    queryKey: ["audit-summary"],
    queryFn: () => apiClient.get<AuditSummary>("/api/v1/audit/summary"),
    refetchInterval: 30000,
  });
}
