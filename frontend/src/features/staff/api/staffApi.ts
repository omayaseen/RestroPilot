import type { RestaurantRole } from "@/features/auth/types/auth";
import type {
  AcceptInvitationResponse,
  Branch,
  BranchWorkspaceResponse,
  Brand,
  InvitationPreview,
  StaffInvitation,
  StaffInvitationCreated,
  StaffMember,
  TenantOverview,
} from "@/features/staff/types/staff";
import { apiRequest } from "@/lib/apiClient";

export function fetchTenantOverview(tenantId: string): Promise<TenantOverview> {
  return apiRequest<TenantOverview>(`/tenants/${tenantId}`);
}

export function fetchBrands(tenantId: string): Promise<Brand[]> {
  return apiRequest<Brand[]>(`/tenants/${tenantId}/brands`);
}

export function createBrand(
  tenantId: string,
  payload: { name: string; slug: string },
): Promise<Brand> {
  return apiRequest<Brand>(`/tenants/${tenantId}/brands`, {
    method: "POST",
    body: payload,
  });
}

export function fetchBranches(tenantId: string): Promise<Branch[]> {
  return apiRequest<Branch[]>(`/tenants/${tenantId}/branches`);
}

export function createBranch(
  tenantId: string,
  payload: {
    brand_id: string;
    name: string;
    code: string;
    timezone: string;
  },
): Promise<Branch> {
  return apiRequest<Branch>(`/tenants/${tenantId}/branches`, {
    method: "POST",
    body: payload,
  });
}

export function fetchBranchSection(
  tenantId: string,
  branchId: string,
  section: "overview" | "kitchen" | "service" | "billing",
): Promise<BranchWorkspaceResponse> {
  return apiRequest<BranchWorkspaceResponse>(
    `/tenants/${tenantId}/branches/${branchId}/${section}`,
  );
}

export function fetchStaffMembers(tenantId: string): Promise<StaffMember[]> {
  return apiRequest<StaffMember[]>(`/tenants/${tenantId}/staff`);
}

export function fetchStaffInvitations(tenantId: string): Promise<StaffInvitation[]> {
  return apiRequest<StaffInvitation[]>(`/tenants/${tenantId}/invitations`);
}

export function createStaffInvitation(
  tenantId: string,
  payload: {
    email: string;
    role: RestaurantRole;
    branch_id: string | null;
    expires_in_hours?: number;
  },
): Promise<StaffInvitationCreated> {
  return apiRequest<StaffInvitationCreated>(`/tenants/${tenantId}/invitations`, {
    method: "POST",
    body: payload,
  });
}

export function revokeStaffInvitation(
  tenantId: string,
  invitationId: string,
): Promise<StaffInvitation> {
  return apiRequest<StaffInvitation>(`/tenants/${tenantId}/invitations/${invitationId}/revoke`, {
    method: "POST",
  });
}

export function previewInvitation(token: string): Promise<InvitationPreview> {
  return apiRequest<InvitationPreview>(`/invitations/${encodeURIComponent(token)}`, {
    skipAuth: true,
  });
}

export function acceptInvitation(
  token: string,
  payload: { full_name?: string; password?: string; phone?: string },
): Promise<AcceptInvitationResponse> {
  return apiRequest<AcceptInvitationResponse>(`/invitations/${encodeURIComponent(token)}/accept`, {
    method: "POST",
    body: payload,
  });
}
