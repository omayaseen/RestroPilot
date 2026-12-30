import {
  clearTokens,
  getAccessToken,
  getRefreshToken,
  setTokens,
} from "@/lib/authStorage";
import { env } from "@/lib/env";

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
    request_id?: string | null;
  };
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly requestId: string | null;
  readonly payload: unknown;

  constructor(
    message: string,
    options: {
      status: number;
      code?: string;
      details?: unknown;
      requestId?: string | null;
      payload?: unknown;
    },
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status;
    this.code = options.code ?? "api_error";
    this.details = options.details ?? null;
    this.requestId = options.requestId ?? null;
    this.payload = options.payload ?? null;
  }
}

export interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  timeoutMs?: number;
  skipAuth?: boolean;
  _retried?: boolean;
}

type UnauthorizedHandler = () => void;
let onUnauthorizedHandler: UnauthorizedHandler | null = null;
let refreshInFlight: Promise<string | null> | null = null;

export function registerUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  onUnauthorizedHandler = handler;
}

const AUTH_NO_REFRESH_PATHS = new Set([
  "/auth/login",
  "/auth/register",
  "/auth/refresh",
  "/auth/logout",
]);

async function attemptTokenRefresh(): Promise<string | null> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) {
    return null;
  }

  if (refreshInFlight) {
    return refreshInFlight;
  }

  refreshInFlight = (async () => {
    try {
      const response = await fetch(`${env.apiBaseUrl}/auth/refresh`, {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });

      if (!response.ok) {
        clearTokens();
        return null;
      }

      const data = (await response.json()) as {
        access_token?: string;
        refresh_token?: string;
      };
      if (!data.access_token || !data.refresh_token) {
        clearTokens();
        return null;
      }
      setTokens(data.access_token, data.refresh_token);
      return data.access_token;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const { body, headers, timeoutMs = 10_000, skipAuth = false, _retried = false, ...rest } = options;
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${env.apiBaseUrl}${normalizedPath}`;
  const token = skipAuth ? null : getAccessToken();

  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(url, {
      ...rest,
      signal: options.signal ?? controller.signal,
      headers: {
        Accept: "application/json",
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });

    if (
      response.status === 401 &&
      !skipAuth &&
      !_retried &&
      !AUTH_NO_REFRESH_PATHS.has(normalizedPath) &&
      getRefreshToken()
    ) {
      const nextToken = await attemptTokenRefresh();
      if (nextToken) {
        return apiRequest<T>(normalizedPath, {
          ...options,
          _retried: true,
        });
      }
      onUnauthorizedHandler?.();
    }

    const contentType = response.headers.get("content-type") ?? "";
    const isJson = contentType.includes("application/json");
    const data: unknown = isJson ? await response.json() : await response.text();

    if (!response.ok) {
      const envelope = isJson ? (data as ApiErrorEnvelope) : undefined;
      throw new ApiError(
        envelope?.error?.message || `Request failed with status ${response.status}`,
        {
          status: response.status,
          code: envelope?.error?.code || `http_${response.status}`,
          details: envelope?.error?.details ?? null,
          requestId: envelope?.error?.request_id ?? response.headers.get("X-Request-ID"),
          payload: data,
        },
      );
    }

    return data as T;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("Request timed out while contacting the backend API", {
        status: 0,
        code: "timeout",
      });
    }
    throw new ApiError(
      err instanceof Error ? err.message : "Network error while contacting backend API",
      {
        status: 0,
        code: "network_error",
      },
    );
  } finally {
    window.clearTimeout(timeoutId);
  }
}
