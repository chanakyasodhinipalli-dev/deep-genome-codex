/**
 * React Query hooks for design partner program and contact requests.
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";
import type {
  DesignPartner,
  DesignPartnerApplication,
  DesignPartnerListResponse,
  ContactRequest,
  ContactRequestResponse,
} from "@deep-genome-codex/shared-types";

export function useSubmitPartnerApplication() {
  return useMutation<DesignPartner, Error, DesignPartnerApplication>({
    mutationFn: (data) =>
      apiClient.post<DesignPartner>(
        "/api/v1/admin/partners/apply",
        data
      ),
  });
}

export function useDesignPartners(
  page: number = 1,
  filters?: { status?: string; region?: string }
) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  if (filters?.status) params.set("status", filters.status);
  if (filters?.region) params.set("region", filters.region);

  return useQuery<DesignPartnerListResponse>({
    queryKey: ["design-partners", page, filters],
    queryFn: () =>
      apiClient.get<DesignPartnerListResponse>(
        `/api/v1/admin/partners?${params.toString()}`
      ),
  });
}

export function useUpdatePartnerStatus() {
  const qc = useQueryClient();
  return useMutation<
    DesignPartner,
    Error,
    { id: string; status: string }
  >({
    mutationFn: ({ id, status }) =>
      apiClient.put<DesignPartner>(
        `/api/v1/admin/partners/${id}/status`,
        { status }
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["design-partners"] }),
  });
}

export function useUpdatePartnerNotes() {
  const qc = useQueryClient();
  return useMutation<
    DesignPartner,
    Error,
    { id: string; notes: string }
  >({
    mutationFn: ({ id, notes }) =>
      apiClient.put<DesignPartner>(
        `/api/v1/admin/partners/${id}/notes`,
        { notes }
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["design-partners"] }),
  });
}

export function useSubmitContactRequest() {
  return useMutation<ContactRequestResponse, Error, ContactRequest>({
    mutationFn: (data) =>
      apiClient.post<ContactRequestResponse>("/api/v1/contact", data),
  });
}
