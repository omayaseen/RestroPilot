import type {
  AuthTokenResponse,
  LoginPayload,
  RegisterPayload,
  UserProfile,
} from "@/features/auth/types/auth";
import { apiRequest } from "@/lib/apiClient";

export function registerCustomer(payload: RegisterPayload): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>("/auth/register", {
    method: "POST",
    body: payload,
    skipAuth: true,
  });
}

export function loginUser(payload: LoginPayload): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>("/auth/login", {
    method: "POST",
    body: payload,
    skipAuth: true,
  });
}

export function logoutUser(refreshToken: string): Promise<{ message: string }> {
  return apiRequest<{ message: string }>("/auth/logout", {
    method: "POST",
    body: { refresh_token: refreshToken },
    skipAuth: true,
  });
}

export function fetchCurrentUser(): Promise<UserProfile> {
  return apiRequest<UserProfile>("/auth/me");
}
