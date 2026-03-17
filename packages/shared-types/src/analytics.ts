/**
 * PLG analytics type definitions for the Deep Genome Research platform.
 */

export interface PLGEvent {
  eventType: string;
  orgId?: string;
  userId?: string;
  eventData?: Record<string, unknown>;
  sessionId?: string;
  source?: string;
  utmSource?: string;
  utmMedium?: string;
  utmCampaign?: string;
}

export interface FunnelStage {
  stageName: string;
  count: number;
  conversionRate: number;
  avgTimeToNextHours?: number;
}

export interface FunnelResponse {
  stages: FunnelStage[];
  totalSignups: number;
  totalConversions: number;
  overallConversionRate: number;
}

export interface CohortRow {
  cohortWeek: string;
  signupCount: number;
  retention: Record<string, number>;
}

export interface CohortResponse {
  cohorts: CohortRow[];
}

export interface ActivationMetric {
  milestoneName: string;
  totalReached: number;
  percentOfSignups: number;
  avgDaysToReach: number;
}

export interface ActivationResponse {
  metrics: ActivationMetric[];
  totalSignups: number;
}

export interface PLGOverview {
  totalSignups: number;
  activeUsers30d: number;
  paidConversionRate: number;
  mrr: number;
  arr: number;
  churnRateMonthly: number;
  avgCreditsPerUser: number;
  topActivationEvents: string[];
}
