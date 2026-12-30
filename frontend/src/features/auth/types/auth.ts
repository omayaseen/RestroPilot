export type RestaurantRole = "owner" | "manager" | "kitchen_staff" | "waiter" | "cashier";
export type TenantStatus = "active" | "suspended" | "archived";

export interface MembershipSummary {
  membership_id: string;
  tenant_id: string;
  tenant_name: string;
  tenant_slug: string;
  tenant_status: TenantStatus;
  branch_id: string | null;
  branch_name: string | null;
  branch_code: string | null;
  role: RestaurantRole;
  is_active: boolean;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  is_active: boolean;
  is_platform_admin: boolean;
  created_at: string;
  memberships: MembershipSummary[];
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserProfile;
}

export interface RegisterPayload {
  email: string;
  password: string;
  full_name: string;
  phone?: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export const ROLE_LABELS: Record<RestaurantRole, string> = {
  owner: "Owner",
  manager: "Manager",
  kitchen_staff: "Kitchen Staff",
  waiter: "Waiter",
  cashier: "Cashier",
};
