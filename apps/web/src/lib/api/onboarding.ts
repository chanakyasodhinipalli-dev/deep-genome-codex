import { useQuery, useMutation } from "@tanstack/react-query";
import { apiClient } from "./client";

export interface OnboardingData {
  role: string;
  organization_name: string;
  organization_type: string;
  research_areas: string[];
  project_name: string;
  project_description: string;
  primary_organism: string;
}

export interface OnboardingStatus {
  completed: boolean;
  completed_at: string | null;
}

export interface OnboardingCompleteResponse {
  message: string;
  organization_id: string;
  project_id: string;
}

export function useOnboardingStatus() {
  return useQuery({
    queryKey: ["onboarding-status"],
    queryFn: () =>
      apiClient.get<OnboardingStatus>("/api/v1/onboarding/status"),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

export function useCompleteOnboarding() {
  return useMutation({
    mutationFn: (data: OnboardingData) =>
      apiClient.post<OnboardingCompleteResponse>(
        "/api/v1/onboarding/complete",
        data
      ),
  });
}
