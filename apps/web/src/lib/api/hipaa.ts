import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type BAAStatus = "draft" | "pending_review" | "active" | "expired" | "terminated";

export interface BAA {
  id: string;
  orgId: string;
  coveredEntity: string;
  businessAssociate: string;
  effectiveDate: string;
  expirationDate: string;
  status: BAAStatus;
  permittedUses: string[];
  permittedDisclosures: string[];
  safeguards: string[];
  breachNotificationPeriodDays: number;
  signedByName: string | null;
  signedByEmail: string | null;
  signedAt: string | null;
  documentUrl: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface ComplianceRequirement {
  id: string;
  category: string;
  requirement: string;
  description: string;
  status: "compliant" | "partial" | "non_compliant" | "not_applicable";
  evidence: string | null;
  lastAssessedAt: string;
  remediationDue: string | null;
}

export interface ComplianceStatus {
  overallScore: number;
  overallStatus: "compliant" | "partial" | "non_compliant";
  requirements: ComplianceRequirement[];
  lastFullAuditAt: string;
  nextAuditDue: string;
  openRemediations: number;
}

export interface PHIAccessLog {
  id: string;
  userId: string;
  userName: string;
  action: string;
  resourceType: string;
  resourceId: string;
  patientIdentifier: string | null;
  accessReason: string;
  ipAddress: string;
  userAgent: string;
  accessGranted: boolean;
  createdAt: string;
}

export interface PHIAccessLogResponse {
  items: PHIAccessLog[];
  total: number;
  page: number;
  pageSize: number;
  hasMore: boolean;
}

export interface EncryptionStatus {
  atRestEncryption: {
    enabled: boolean;
    algorithm: string;
    keyProvider: string;
    cmkId: string;
    cmkArn: string;
    lastRotatedAt: string;
    autoRotationEnabled: boolean;
    rotationPeriodDays: number;
  };
  inTransitEncryption: {
    enabled: boolean;
    tlsVersion: string;
    certificateExpiry: string;
    hsts: boolean;
  };
  fieldLevelEncryption: {
    enabled: boolean;
    encryptedFields: string[];
    algorithm: string;
  };
}

export interface DataInventoryItem {
  id: string;
  category: string;
  dataType: string;
  description: string;
  containsPhi: boolean;
  storageLocation: string;
  encryptionStatus: "encrypted" | "unencrypted";
  retentionPeriodDays: number;
  accessControls: string[];
  lastAuditedAt: string;
}

export function useBAA() {
  return useQuery({
    queryKey: ["baa"],
    queryFn: () => apiClient.get<BAA>("/api/v1/hipaa/baa"),
  });
}

export function useCreateBAA() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      coveredEntity: string;
      businessAssociate: string;
      effectiveDate: string;
      expirationDate: string;
      permittedUses: string[];
      permittedDisclosures: string[];
      safeguards: string[];
      breachNotificationPeriodDays: number;
    }) => apiClient.post<BAA>("/api/v1/hipaa/baa", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["baa"] });
    },
  });
}

export function useUpdateBAA() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      ...data
    }: {
      id: string;
      status?: BAAStatus;
      signedByName?: string;
      signedByEmail?: string;
      permittedUses?: string[];
      permittedDisclosures?: string[];
      safeguards?: string[];
    }) => apiClient.put<BAA>(`/api/v1/hipaa/baa/${id}`, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["baa"] });
    },
  });
}

export function useComplianceStatus() {
  return useQuery({
    queryKey: ["compliance-status"],
    queryFn: () =>
      apiClient.get<ComplianceStatus>("/api/v1/hipaa/compliance-status"),
    refetchInterval: 60000,
  });
}

export function usePHIAccessLog(page: number = 1, pageSize: number = 20) {
  return useQuery({
    queryKey: ["phi-access-log", page, pageSize],
    queryFn: () =>
      apiClient.get<PHIAccessLogResponse>(
        `/api/v1/hipaa/phi-access-log?page=${page}&page_size=${pageSize}`
      ),
  });
}

export function useEncryptionStatus() {
  return useQuery({
    queryKey: ["encryption-status"],
    queryFn: () =>
      apiClient.get<EncryptionStatus>("/api/v1/hipaa/encryption-status"),
  });
}

export function useDataInventory() {
  return useQuery({
    queryKey: ["data-inventory"],
    queryFn: () =>
      apiClient.get<DataInventoryItem[]>("/api/v1/hipaa/data-inventory"),
  });
}
