/**
 * Billing and pricing type definitions for the Deep Genome Research platform.
 */

export interface PricingTier {
  id: string;
  name: string;
  slug: string;
  priceMonthly: number;
  priceAnnual: number;
  features: string[];
  creditLimit: number;
  maxSeats: number;
  isPopular: boolean;
  ctaLabel: string;
}

export interface PricingResponse {
  tiers: PricingTier[];
  currentTier: string | null;
}

export interface CheckoutSessionRequest {
  plan: string;
  billingPeriod: "monthly" | "annual";
  successUrl?: string;
  cancelUrl?: string;
}

export interface CheckoutSessionResponse {
  sessionId: string;
  checkoutUrl: string;
}

export interface CustomerPortalResponse {
  portalUrl: string;
}

export interface CreditBalance {
  orgId: string;
  balance: number;
  usedThisPeriod: number;
  limit: number;
  usagePercent: number;
}

export interface SubscriptionStatus {
  orgId: string;
  plan: string;
  status: string;
  currentPeriodStart: string;
  currentPeriodEnd: string;
  cancelAtPeriodEnd: boolean;
  stripeCustomerId: string;
  stripeSubscriptionId: string;
  paymentMethod: {
    brand: string;
    last4: string;
    expMonth: number;
    expYear: number;
  };
}

export interface AcademicSignupRequest {
  email: string;
  institution: string;
  researchArea: string;
  piName: string;
}

export interface AcademicSignupResponse {
  orgId: string;
  message: string;
  verificationStatus: string;
}
