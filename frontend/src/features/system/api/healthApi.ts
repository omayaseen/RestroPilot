import { ApiError, apiRequest } from "@/lib/apiClient";
import type { HealthResponse } from "@/features/system/types/health";

export async function fetchSystemHealth(): Promise<HealthResponse> {
  try {
    return await apiRequest<HealthResponse>("/health");
  } catch (err) {
    // Backend returns HTTP 503 with a valid HealthResponse body when the DB is degraded.
    if (
      err instanceof ApiError &&
      err.status === 503 &&
      err.payload &&
      typeof err.payload === "object" &&
      "database" in err.payload
    ) {
      return err.payload as HealthResponse;
    }
    throw err;
  }
}
