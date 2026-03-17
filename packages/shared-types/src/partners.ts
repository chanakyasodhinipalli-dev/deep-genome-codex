/**
 * Design partner program type definitions for the Deep Genome Research platform.
 */

export interface DesignPartner {
  id: string;
  companyName: string;
  contactName: string;
  contactEmail: string;
  industry: string;
  companySize: string;
  status: "applied" | "approved" | "active" | "graduated" | "declined";
  region: string;
  partnershipStartDate?: string;
  notes?: string;
  useCaseSummary?: string;
}

export interface DesignPartnerApplication {
  companyName: string;
  contactName: string;
  contactEmail: string;
  industry: string;
  companySize: string;
  region: string;
  useCaseDescription: string;
}

export interface DesignPartnerListResponse {
  items: DesignPartner[];
  total: number;
  page: number;
  pageSize: number;
}

export interface ContactRequest {
  firstName: string;
  lastName: string;
  email: string;
  company: string;
  jobTitle: string;
  companySize: string;
  message: string;
  requestType: string;
}

export interface ContactRequestResponse {
  id: string;
  message: string;
  estimatedResponseTime: string;
}
