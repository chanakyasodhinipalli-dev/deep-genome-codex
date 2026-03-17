import { useQuery } from "@tanstack/react-query";
import { apiClient } from "./client";

export interface User {
  id: string;
  email: string;
  name: string;
  picture?: string;
  orgIds: string[];
}

export interface Organization {
  id: string;
  name: string;
  displayName: string;
  memberCount: number;
  plan: "free" | "pro" | "enterprise";
  createdAt: string;
}

export function useUser() {
  return useQuery({
    queryKey: ["user"],
    queryFn: async () => {
      const res = await fetch("/api/auth/me", { credentials: "same-origin" });
      if (!res.ok) return null;
      return res.json() as Promise<User>;
    },
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

export function useOrganizations() {
  return useQuery({
    queryKey: ["organizations"],
    queryFn: () => apiClient.get<Organization[]>("/api/v1/organizations"),
    staleTime: 10 * 60 * 1000,
  });
}

export function useOrganization(orgId: string | null) {
  return useQuery({
    queryKey: ["organization", orgId],
    queryFn: () => apiClient.get<Organization>(`/api/v1/organizations/${orgId}`),
    enabled: !!orgId,
    staleTime: 10 * 60 * 1000,
  });
}
