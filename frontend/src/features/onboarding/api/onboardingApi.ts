import type {
  ApplicationSubmissionPayload,
  OwnerRegisterPayload,
  OwnerRegisterResponse,
  RestaurantApplication,
  RestaurantApplicationStatus,
} from "@/features/onboarding/types/onboarding";
import { apiRequest } from "@/lib/apiClient";

export function registerOwnerAndApply(
  payload: OwnerRegisterPayload,
): Promise<OwnerRegisterResponse> {
  return apiRequest<OwnerRegisterResponse>("/onboarding/register-owner", {
    method: "POST",
    body: payload,
    skipAuth: true,
  });
}

export function submitRestaurantApplication(
  payload: ApplicationSubmissionPayload,
): Promise<RestaurantApplication> {
  return apiRequest<RestaurantApplication>("/onboarding/applications", {
    method: "POST",
    body: payload,
  });
}

export function fetchMyApplications(): Promise<RestaurantApplication[]> {
  return apiRequest<RestaurantApplication[]>("/onboarding/applications/me");
}

export function adminFetchApplications(
  statusFilter?: RestaurantApplicationStatus | "all",
): Promise<RestaurantApplication[]> {
  const query =
    statusFilter && statusFilter !== "all" ? `?status_filter=${statusFilter}` : "";
  return apiRequest<RestaurantApplication[]>(`/admin/applications${query}`);
}

export function adminApproveApplication(
  applicationId: string,
  reviewNotes?: string,
): Promise<RestaurantApplication> {
  return apiRequest<RestaurantApplication>(`/admin/applications/${applicationId}/approve`, {
    method: "POST",
    body: { review_notes: reviewNotes?.trim() || null },
  });
}

export function adminRejectApplication(
  applicationId: string,
  reviewNotes: string,
): Promise<RestaurantApplication> {
  return apiRequest<RestaurantApplication>(`/admin/applications/${applicationId}/reject`, {
    method: "POST",
    body: { review_notes: reviewNotes },
  });
}

export function adminSuspendApplication(
  applicationId: string,
  reviewNotes?: string,
): Promise<RestaurantApplication> {
  return apiRequest<RestaurantApplication>(`/admin/applications/${applicationId}/suspend`, {
    method: "POST",
    body: { review_notes: reviewNotes?.trim() || null },
  });
}
