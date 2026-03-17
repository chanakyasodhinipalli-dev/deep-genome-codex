/**
 * React Query hooks for billing, pricing, and subscription management.
 */

import { useQuery, useMutation } from "@tanstack/react-query";
import { apiClient } from "./client";
import type {
  PricingResponse,
  CheckoutSessionRequest,
  CheckoutSessionResponse,
  CustomerPortalResponse,
  CreditBalance,
  SubscriptionStatus,
  AcademicSignupRequest,
  AcademicSignupResponse,
} from "@deep-genome-codex/shared-types";

export function usePricingTiers() {
  return useQuery<PricingResponse>({
    queryKey: ["pricing-tiers"],
    queryFn: () => apiClient.get<PricingResponse>("/api/v1/billing/pricing"),
    staleTime: 5 * 60 * 1000,
  });
}

export function useCurrentPricing() {
  return useQuery<PricingResponse>({
    queryKey: ["pricing-current"],
    queryFn: () =>
      apiClient.get<PricingResponse>("/api/v1/billing/pricing/current"),
  });
}

export function useCreateCheckout() {
  return useMutation<CheckoutSessionResponse, Error, CheckoutSessionRequest>({
    mutationFn: (data) =>
      apiClient.post<CheckoutSessionResponse>(
        "/api/v1/billing/checkout",
        data
      ),
  });
}

export function useCreatePortalSession() {
  return useMutation<CustomerPortalResponse, Error, void>({
    mutationFn: () =>
      apiClient.post<CustomerPortalResponse>("/api/v1/billing/portal"),
  });
}

export function useCreditBalance() {
  return useQuery<CreditBalance>({
    queryKey: ["credit-balance"],
    queryFn: () => apiClient.get<CreditBalance>("/api/v1/billing/credits"),
    refetchInterval: 30 * 1000,
  });
}

export function useSubscriptionStatus() {
  return useQuery<SubscriptionStatus>({
    queryKey: ["subscription-status"],
    queryFn: () =>
      apiClient.get<SubscriptionStatus>("/api/v1/billing/subscription"),
  });
}

export function useAcademicSignup() {
  return useMutation<AcademicSignupResponse, Error, AcademicSignupRequest>({
    mutationFn: (data) =>
      apiClient.post<AcademicSignupResponse>(
        "/api/v1/billing/academic/register",
        data
      ),
  });
}
