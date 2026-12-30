import type {
  BranchCreatePayload,
  BranchProfile,
  BranchUpdatePayload,
  BrandProfile,
  BrandUpdatePayload,
  PublicBrandDetail,
} from "@/features/restaurants/types/restaurant";
import { apiRequest } from "@/lib/apiClient";

export function fetchBrandProfiles(tenantId: string): Promise<BrandProfile[]> {
  return apiRequest<BrandProfile[]>(`/tenants/${tenantId}/brands`);
}

export function createBrandProfile(
  tenantId: string,
  payload: {
    name: string;
    slug: string;
    description?: string | null;
    logo_url?: string | null;
    contact_email?: string | null;
    contact_phone?: string | null;
    website_url?: string | null;
    cuisine_types?: string[];
    is_public?: boolean;
  },
): Promise<BrandProfile> {
  return apiRequest<BrandProfile>(`/tenants/${tenantId}/brands`, {
    method: "POST",
    body: payload,
  });
}

export function updateBrandProfile(
  tenantId: string,
  brandId: string,
  payload: BrandUpdatePayload,
): Promise<BrandProfile> {
  return apiRequest<BrandProfile>(`/tenants/${tenantId}/brands/${brandId}`, {
    method: "PATCH",
    body: payload,
  });
}

export function fetchBranchProfiles(
  tenantId: string,
  brandId?: string,
): Promise<BranchProfile[]> {
  const query = brandId ? `?brand_id=${brandId}` : "";
  return apiRequest<BranchProfile[]>(`/tenants/${tenantId}/branches${query}`);
}

export function createBranchProfile(
  tenantId: string,
  payload: BranchCreatePayload,
): Promise<BranchProfile> {
  return apiRequest<BranchProfile>(`/tenants/${tenantId}/branches`, {
    method: "POST",
    body: payload,
  });
}

export function updateBranchProfile(
  tenantId: string,
  branchId: string,
  payload: BranchUpdatePayload,
): Promise<BranchProfile> {
  return apiRequest<BranchProfile>(`/tenants/${tenantId}/branches/${branchId}`, {
    method: "PATCH",
    body: payload,
  });
}

export function deactivateBranch(tenantId: string, branchId: string): Promise<BranchProfile> {
  return apiRequest<BranchProfile>(`/tenants/${tenantId}/branches/${branchId}/deactivate`, {
    method: "POST",
  });
}

export function activateBranch(tenantId: string, branchId: string): Promise<BranchProfile> {
  return apiRequest<BranchProfile>(`/tenants/${tenantId}/branches/${branchId}/activate`, {
    method: "POST",
  });
}

export function fetchPublicBrandDetail(brandSlug: string): Promise<PublicBrandDetail> {
  return apiRequest<PublicBrandDetail>(`/public/brands/${encodeURIComponent(brandSlug)}`, {
    skipAuth: true,
  });
}
