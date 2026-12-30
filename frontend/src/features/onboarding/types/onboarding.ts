import type { AuthTokenResponse } from "@/features/auth/types/auth";

export type RestaurantApplicationStatus = "pending" | "approved" | "rejected" | "suspended";

export interface RestaurantApplication {
  id: string;
  applicant_user_id: string;
  applicant_email: string;
  applicant_full_name: string;
  business_name: string;
  business_slug: string;
  brand_name: string;
  branch_name: string;
  branch_code: string;
  timezone: string;
  address_line: string | null;
  city: string | null;
  country_code: string | null;
  contact_phone: string | null;
  notes: string | null;
  status: RestaurantApplicationStatus;
  reviewed_by_user_id: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  tenant_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApplicationSubmissionPayload {
  business_name: string;
  business_slug: string;
  brand_name: string;
  branch_name: string;
  branch_code: string;
  timezone: string;
  address_line?: string;
  city?: string;
  country_code?: string;
  contact_phone?: string;
  notes?: string;
}

export interface OwnerRegisterPayload extends ApplicationSubmissionPayload {
  email: string;
  password: string;
  full_name: string;
  phone?: string;
}

export interface OwnerRegisterResponse {
  auth: AuthTokenResponse;
  application: RestaurantApplication;
}
