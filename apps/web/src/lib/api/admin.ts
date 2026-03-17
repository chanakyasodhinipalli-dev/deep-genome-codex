/**
 * Admin API client for SSO connections, security policies, and breach incidents.
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

// ── SSO Connections ────────────────────────────────────────────────

export interface SSOConnection {
  id: string;
  org_id: string;
  provider: "saml" | "oidc";
  display_name: string;
  issuer_url: string | null;
  is_active: boolean;
  enforce_sso: boolean;
  auto_provision_users: boolean;
  default_role: string;
  last_used_at: string | null;
  created_at: string;
}

export interface SSOConnectionCreate {
  provider: "saml" | "oidc";
  display_name: string;
  issuer_url?: string;
  metadata_url?: string;
  client_id?: string;
  client_secret?: string;
  discovery_endpoint?: string;
  authorization_endpoint?: string;
  token_endpoint?: string;
  userinfo_endpoint?: string;
  jwks_uri?: string;
  scopes?: string[];
  attribute_mapping?: Record<string, string>;
  default_role?: string;
  auto_provision_users?: boolean;
  enforce_sso?: boolean;
}

export function useSSOConnections() {
  return useQuery<SSOConnection[]>({
    queryKey: ["sso-connections"],
    queryFn: () => apiClient.get<SSOConnection[]>("/api/v1/sso/connections"),
  });
}

export function useCreateSSOConnection() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: SSOConnectionCreate) =>
      apiClient.post<SSOConnection>("/api/v1/sso/connections", data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sso-connections"] }),
  });
}

export function useDeleteSSOConnection() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiClient.delete(`/api/v1/sso/connections/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sso-connections"] }),
  });
}

// ── Security Policies ──────────────────────────────────────────────

export interface SecurityPolicy {
  mfa_required: boolean;
  mfa_methods: string[];
  session_timeout_minutes: number;
  max_concurrent_sessions: number;
  ip_allowlist: string[] | null;
  ip_denylist: string[] | null;
  allowed_email_domains: string[] | null;
  data_retention_days: number;
  api_rate_limit_per_minute: number;
  max_api_keys_per_user: number;
  password_min_length: number;
  password_require_uppercase: boolean;
  password_require_number: boolean;
  password_require_special: boolean;
}

export function useSecurityPolicy() {
  return useQuery<SecurityPolicy>({
    queryKey: ["security-policy"],
    queryFn: () => apiClient.get<SecurityPolicy>("/api/v1/admin/security-policy"),
  });
}

export function useUpdateSecurityPolicy() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: Partial<SecurityPolicy>) =>
      apiClient.put<SecurityPolicy>("/api/v1/admin/security-policy", data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["security-policy"] }),
  });
}

// ── Breach Incidents ───────────────────────────────────────────────

export interface BreachIncident {
  id: string;
  org_id: string | null;
  severity: "critical" | "high" | "medium" | "low";
  category: string;
  title: string;
  status: string;
  detection_method: string;
  source_ip: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface BreachIncidentDetail extends BreachIncident {
  description: string;
  affected_resources: unknown[];
  containment_actions: unknown[];
  root_cause: string | null;
  remediation_steps: unknown[];
  updated_at: string;
}

export function useBreachIncidents(status?: string) {
  const params = status ? `?status=${status}` : "";
  return useQuery<{ items: BreachIncident[]; total: number }>({
    queryKey: ["breach-incidents", status],
    queryFn: () =>
      apiClient.get<{ items: BreachIncident[]; total: number }>(
        `/api/v1/admin/breach-incidents${params}`
      ),
  });
}

export function useBreachIncident(id: string) {
  return useQuery<BreachIncidentDetail>({
    queryKey: ["breach-incident", id],
    queryFn: () =>
      apiClient.get<BreachIncidentDetail>(`/api/v1/admin/breach-incidents/${id}`),
    enabled: !!id,
  });
}

// ── Vendor Assessments ─────────────────────────────────────────────

export interface VendorAssessment {
  id: string;
  vendor_name: string;
  vendor_type: string;
  risk_level: string;
  data_classification: string;
  soc2_certified: boolean;
  hipaa_compliant: boolean;
  status: string;
  last_review_at: string | null;
  next_review_at: string | null;
}

export function useVendorAssessments() {
  return useQuery<VendorAssessment[]>({
    queryKey: ["vendor-assessments"],
    queryFn: () =>
      apiClient.get<VendorAssessment[]>("/api/v1/admin/vendor-assessments"),
  });
}
