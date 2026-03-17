/**
 * Onboarding type definitions for the Deep Genome Research platform.
 */

export interface OnboardingData {
  role: string;
  organizationName: string;
  organizationType: string;
  researchAreas: string[];
  projectName: string;
  projectDescription?: string;
  primaryOrganism: string;
}

export interface OnboardingStatus {
  completed: boolean;
  completedAt?: string;
  skipped?: boolean;
}
