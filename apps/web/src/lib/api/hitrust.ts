import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type AssessmentStatus =
  | "not_started"
  | "in_progress"
  | "submitted"
  | "validated"
  | "certified";

export type ControlStatus =
  | "not_assessed"
  | "compliant"
  | "partially_compliant"
  | "non_compliant"
  | "not_applicable";

export type MaturityLevel =
  | "policy"
  | "procedure"
  | "implemented"
  | "measured"
  | "managed";

export type GapSeverity = "critical" | "high" | "medium" | "low";

export interface HITRUSTAssessment {
  id: string;
  orgId: string;
  csfVersion: string;
  assessmentType: "self" | "validated" | "certified";
  status: AssessmentStatus;
  assessorName: string;
  assessorOrg: string;
  maturityScore: number;
  totalControls: number;
  assessedControls: number;
  startedAt: string;
  targetCompletionDate: string;
  completedAt: string | null;
  certifiedUntil: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface ControlMapping {
  id: string;
  assessmentId: string;
  controlId: string;
  controlName: string;
  category: string;
  domain: string;
  status: ControlStatus;
  maturityLevel: MaturityLevel | null;
  score: number;
  maxScore: number;
  evidenceCount: number;
  lastAssessedAt: string | null;
  notes: string;
  mappedFrameworks: string[];
}

export interface ControlMappingFilters {
  category?: string;
  status?: ControlStatus;
  domain?: string;
  search?: string;
}

export interface ComplianceDashboard {
  assessmentId: string;
  overallScore: number;
  maturityScore: number;
  controlsByStatus: {
    not_assessed: number;
    compliant: number;
    partially_compliant: number;
    non_compliant: number;
    not_applicable: number;
  };
  maturityDistribution: {
    policy: number;
    procedure: number;
    implemented: number;
    measured: number;
    managed: number;
  };
  domainScores: {
    domain: string;
    score: number;
    maxScore: number;
    controlCount: number;
  }[];
  trendData: {
    date: string;
    score: number;
  }[];
}

export interface RemediationItem {
  id: string;
  controlId: string;
  controlName: string;
  severity: GapSeverity;
  description: string;
  recommendation: string;
  assignee: string | null;
  dueDate: string;
  status: "open" | "in_progress" | "completed" | "deferred";
  completedAt: string | null;
}

export interface RemediationPlan {
  assessmentId: string;
  items: RemediationItem[];
  totalOpen: number;
  totalInProgress: number;
  totalCompleted: number;
  totalDeferred: number;
}

export interface GapAnalysis {
  assessmentId: string;
  totalGaps: number;
  gapsBySeverity: {
    critical: number;
    high: number;
    medium: number;
    low: number;
  };
  gapsByDomain: {
    domain: string;
    critical: number;
    high: number;
    medium: number;
    low: number;
  }[];
  topGaps: {
    controlId: string;
    controlName: string;
    domain: string;
    severity: GapSeverity;
    description: string;
    impact: string;
  }[];
}

export interface ComplianceReport {
  id: string;
  assessmentId: string;
  generatedAt: string;
  format: "pdf" | "xlsx" | "json";
  downloadUrl: string;
  expiresAt: string;
}

export interface EvidenceSubmission {
  type: "document" | "screenshot" | "log" | "config" | "attestation";
  title: string;
  description: string;
  fileUrl?: string;
  content?: string;
}

export interface Evidence {
  id: string;
  mappingId: string;
  type: string;
  title: string;
  description: string;
  fileUrl: string | null;
  submittedBy: string;
  submittedAt: string;
  verified: boolean;
  verifiedBy: string | null;
  verifiedAt: string | null;
}

export function useHITRUSTAssessment() {
  return useQuery({
    queryKey: ["hitrust-assessment"],
    queryFn: () =>
      apiClient.get<HITRUSTAssessment>("/api/v1/hitrust/assessment"),
  });
}

export function useCreateHITRUSTAssessment() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      csfVersion: string;
      assessmentType: "self" | "validated" | "certified";
      assessorName: string;
      assessorOrg: string;
      targetCompletionDate: string;
    }) => apiClient.post<HITRUSTAssessment>("/api/v1/hitrust/assessment", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["hitrust-assessment"] });
    },
  });
}

export function useUpdateHITRUSTAssessment() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      status?: AssessmentStatus;
      assessorName?: string;
      assessorOrg?: string;
      targetCompletionDate?: string;
    }) => apiClient.put<HITRUSTAssessment>("/api/v1/hitrust/assessment", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["hitrust-assessment"] });
      queryClient.invalidateQueries({ queryKey: ["hitrust-dashboard"] });
    },
  });
}

export function useControlMappings(
  assessmentId: string | undefined,
  filters?: ControlMappingFilters
) {
  const params = new URLSearchParams();
  if (filters?.category) params.set("category", filters.category);
  if (filters?.status) params.set("status", filters.status);
  if (filters?.domain) params.set("domain", filters.domain);
  if (filters?.search) params.set("search", filters.search);
  const qs = params.toString();

  return useQuery({
    queryKey: ["hitrust-controls", assessmentId, filters],
    queryFn: () =>
      apiClient.get<ControlMapping[]>(
        `/api/v1/hitrust/assessment/${assessmentId}/controls${qs ? `?${qs}` : ""}`
      ),
    enabled: !!assessmentId,
  });
}

export function useUpdateControlMapping() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      mappingId,
      ...data
    }: {
      mappingId: string;
      status?: ControlStatus;
      maturityLevel?: MaturityLevel;
      notes?: string;
      score?: number;
    }) =>
      apiClient.put<ControlMapping>(
        `/api/v1/hitrust/controls/${mappingId}`,
        data
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["hitrust-controls"] });
      queryClient.invalidateQueries({ queryKey: ["hitrust-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["hitrust-gap-analysis"] });
    },
  });
}

export function useComplianceDashboard() {
  return useQuery({
    queryKey: ["hitrust-dashboard"],
    queryFn: () =>
      apiClient.get<ComplianceDashboard>("/api/v1/hitrust/dashboard"),
    refetchInterval: 60000,
  });
}

export function useRemediationPlan() {
  return useQuery({
    queryKey: ["hitrust-remediation"],
    queryFn: () =>
      apiClient.get<RemediationPlan>("/api/v1/hitrust/remediation"),
  });
}

export function useGenerateComplianceReport() {
  return useMutation({
    mutationFn: (data?: { format?: "pdf" | "xlsx" | "json" }) =>
      apiClient.post<ComplianceReport>("/api/v1/hitrust/report", data),
  });
}

export function useCollectEvidence() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      mappingId,
      ...data
    }: EvidenceSubmission & { mappingId: string }) =>
      apiClient.post<Evidence>(
        `/api/v1/hitrust/controls/${mappingId}/evidence`,
        data
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["hitrust-controls"] });
    },
  });
}

export function useGapAnalysis() {
  return useQuery({
    queryKey: ["hitrust-gap-analysis"],
    queryFn: () =>
      apiClient.get<GapAnalysis>("/api/v1/hitrust/gap-analysis"),
  });
}
