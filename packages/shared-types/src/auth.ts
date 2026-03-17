/** Roles available to users within an organization. */
export type UserRole = "owner" | "admin" | "member" | "viewer";

/** Subscription plan tiers. */
export type PlanTier = "academic" | "starter" | "professional" | "enterprise";

/** Authenticated user profile. */
export interface User {
  id: string;
  email: string;
  name: string;
  avatarUrl?: string;
  orgId: string;
  role: UserRole;
  createdAt: string;
  updatedAt: string;
}

/** Organization / tenant in the multi-tenant system. */
export interface Organization {
  id: string;
  name: string;
  slug: string;
  plan: PlanTier;
  createdAt: string;
  memberCount: number;
}

/** Active authentication session. */
export interface AuthSession {
  user: User;
  organization: Organization;
  accessToken: string;
  expiresAt: string;
}
