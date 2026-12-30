import type { AuthTokenResponse, RestaurantRole, TenantStatus } from "@/features/auth/types/auth";

export type InvitationStatus = "pending" | "accepted" | "revoked" | "expired";

export interface TenantOverview {
  id: string;
  name: string;
  slug: string;
  status: TenantStatus;
  effective_roles: RestaurantRole[];
  has_tenant_wide_access: boolean;
  brand_count: number;
  accessible_branch_count: number;
}

export interface Brand {
  id: string;
  tenant_id: string;
  name: string;
  slug: string;
  is_active: boolean;
  created_at: string;
}

export interface Branch {
  id: string;
  tenant_id: string;
  brand_id: string;
  brand_name: string;
  name: string;
  code: string;
  timezone: string;
  address_line: string | null;
  city: string | null;
  country_code: string | null;
  is_active: boolean;
  created_at: string;
}

export interface BranchWorkspaceResponse {
  tenant_id: string;
  tenant_name: string;
  branch_id: string;
  branch_name: string;
  branch_code: string;
  section: string;
  effective_roles: RestaurantRole[];
  allowed_sections: string[];
  message: string;
}

export interface StaffMember {
  membership_id: string;
  user_id: string;
  email: string;
  full_name: string;
  branch_id: string | null;
  branch_name: string | null;
  branch_code: string | null;
  role: RestaurantRole;
  is_active: boolean;
  created_at: string;
}

export interface StaffInvitation {
  id: string;
  tenant_id: string;
  branch_id: string | null;
  branch_name: string | null;
  email: string;
  role: RestaurantRole;
  status: InvitationStatus;
  expires_at: string;
  accepted_at: string | null;
  created_at: string;
}

export interface StaffInvitationCreated extends StaffInvitation {
  invite_token: string;
  invite_path: string;
}

export interface InvitationPreview {
  tenant_name: string;
  branch_name: string | null;
  email: string;
  role: RestaurantRole;
  status: InvitationStatus;
  expires_at: string;
  is_existing_user: boolean;
}

export interface AcceptInvitationResponse {
  auth: AuthTokenResponse;
  tenant_id: string;
  tenant_name: string;
  branch_id: string | null;
  role: RestaurantRole;
}
