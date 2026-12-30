export interface DatabaseHealth {
  status: "healthy" | "unhealthy";
  latency_ms: number | null;
  error: string | null;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  environment: string;
  database: DatabaseHealth;
  timestamp: string;
}
