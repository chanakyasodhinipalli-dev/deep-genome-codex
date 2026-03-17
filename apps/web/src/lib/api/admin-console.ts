import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type UserRole = "owner" | "admin" | "member" | "viewer";
export type UserStatus = "active" | "inactive" | "suspended";

export interface AdminUser {
  id: string;
  name: string;
  email: string;
  picture: string | null;
  role: UserRole;
  status: UserStatus;
  lastLoginAt: string | null;
  createdAt: string;
  mfaEnabled: boolean;
  ssoLinked: boolean;
}

export interface AdminUsersResponse {
  items: AdminUser[];
  total: number;
  page: number;
  pageSize: number;
  hasMore: boolean;
}

export interface UsageSummary {
  totalProjects: number;
  totalDatasets: number;
  totalAnalyses: number;
  storageUsedBytes: number;
  storageLimitBytes: number;
  aiCreditsUsed: number;
  aiCreditsLimit: number;
  apiCallsThisMonth: number;
  apiCallLimit: number;
  activeUsers: number;
  totalUsers: number;
  gpuHoursUsed: number;
  gpuHoursLimit: number;
}

export interface UsageTrend {
  date: string;
  apiCalls: number;
  aiCredits: number;
  storageBytes: number;
  activeUsers: number;
  gpuHours: number;
}

export interface BillingPlan {
  id: string;
  name: string;
  tier: "free" | "professional" | "enterprise";
  pricePerMonth: number;
  maxSeats: number;
  features: string[];
}

export interface Invoice {
  id: string;
  amount: number;
  currency: string;
  status: "paid" | "pending" | "overdue" | "void";
  description: string;
  invoiceDate: string;
  dueDate: string;
  paidAt: string | null;
  pdfUrl: string | null;
}

export interface BillingOverview {
  plan: BillingPlan;
  currentSeats: number;
  nextBillingDate: string;
  aiCreditsBalance: number;
  aiCreditsLimit: number;
  monthlySpend: number;
  invoices: Invoice[];
  usageBreakdown: {
    category: string;
    amount: number;
    unit: string;
    cost: number;
  }[];
}

export interface DataRetentionPolicy {
  id: string;
  auditLogRetentionDays: number;
  analysisResultRetentionDays: number;
  deletedDataRetentionDays: number;
  phiRetentionDays: number;
  autoDeleteEnabled: boolean;
  lastPurgeAt: string | null;
  nextPurgeAt: string | null;
  updatedAt: string;
}

export function useAdminUsers(
  page: number = 1,
  filters?: { search?: string; role?: UserRole; status?: UserStatus }
) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  if (filters?.search) params.set("search", filters.search);
  if (filters?.role) params.set("role", filters.role);
  if (filters?.status) params.set("status", filters.status);

  return useQuery({
    queryKey: ["admin-users", page, filters],
    queryFn: () =>
      apiClient.get<AdminUsersResponse>(
        `/api/v1/admin/users?${params.toString()}`
      ),
  });
}

export function useUpdateUserRole() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: UserRole }) =>
      apiClient.put<AdminUser>(`/api/v1/admin/users/${userId}/role`, {
        role,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    },
  });
}

export function useUpdateUserStatus() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      userId,
      status,
    }: {
      userId: string;
      status: UserStatus;
    }) =>
      apiClient.put<AdminUser>(`/api/v1/admin/users/${userId}/status`, {
        status,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    },
  });
}

export function useInviteUser() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: { email: string; role: UserRole }) =>
      apiClient.post<void>("/api/v1/admin/users/invite", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    },
  });
}

export function useUsageSummary() {
  return useQuery({
    queryKey: ["usage-summary"],
    queryFn: () =>
      apiClient.get<UsageSummary>("/api/v1/admin/usage"),
    refetchInterval: 60000,
  });
}

export function useUsageTrends() {
  return useQuery({
    queryKey: ["usage-trends"],
    queryFn: () =>
      apiClient.get<UsageTrend[]>("/api/v1/admin/usage/trends"),
  });
}

export function useBillingOverview() {
  return useQuery({
    queryKey: ["billing-overview"],
    queryFn: () =>
      apiClient.get<BillingOverview>("/api/v1/admin/billing"),
  });
}

export function usePurchaseCredits() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: { amount: number; paymentMethodId?: string }) =>
      apiClient.post<{ balance: number }>(
        "/api/v1/admin/billing/credits",
        data
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["billing-overview"] });
      queryClient.invalidateQueries({ queryKey: ["usage-summary"] });
    },
  });
}

export function useDataRetentionPolicy() {
  return useQuery({
    queryKey: ["data-retention-policy"],
    queryFn: () =>
      apiClient.get<DataRetentionPolicy>("/api/v1/admin/data-retention"),
  });
}

export function useUpdateDataRetention() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: Partial<DataRetentionPolicy>) =>
      apiClient.put<DataRetentionPolicy>(
        "/api/v1/admin/data-retention",
        data
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["data-retention-policy"],
      });
    },
  });
}
