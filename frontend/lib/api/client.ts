"use client";

import { getTenantId } from "@/stores/tenant.store";

export interface ApiError {
  code: string;
  message: string;
  status: number;
  fieldErrors?: Record<string, string>;
  requestId?: string;
}

class ApiRequestError extends Error {
  public status: number;
  public code: string;
  public fieldErrors?: Record<string, string>;
  public requestId?: string;

  constructor(error: ApiError) {
    super(error.message);
    this.name = "ApiRequestError";
    this.status = error.status;
    this.code = error.code;
    this.fieldErrors = error.fieldErrors;
    this.requestId = error.requestId;
  }
}

const BASE_URL = typeof window !== "undefined" ? "" : (process.env.NEXT_PUBLIC_API_URL || "");

async function attemptRefresh(): Promise<boolean> {
  try {
    const res = await fetch("/api/auth/refresh", { method: "POST" });
    return res.ok;
  } catch {
    return false;
  }
}

/**
 * Fetch wrapper with automatic 401 → refresh → retry logic.
 * - On 401: calls /api/auth/refresh, if success retries original request once
 * - On second 401: redirects to /login
 * - On 403: throws without retry
 * - On 5xx: normalizes error
 */
export async function apiFetch<T = unknown>(
  url: string,
  options: RequestInit = {}
): Promise<T> {
  const fullUrl = url.startsWith("/") ? `${BASE_URL}${url}` : url;

  const defaultHeaders: Record<string, string> = {
    "Content-Type": "application/json",
  };

  // Inject tenant context header when available
  const tenantId = getTenantId();
  if (tenantId) {
    defaultHeaders["X-Company-Id"] = tenantId;
  }

  const mergedOptions: RequestInit = {
    ...options,
    headers: {
      ...defaultHeaders,
      ...(options.headers as Record<string, string>),
    },
    credentials: "same-origin",
  };

  let response = await fetch(fullUrl, mergedOptions);

  // Handle 401 — attempt token refresh and retry once
  if (response.status === 401) {
    const refreshed = await attemptRefresh();

    if (refreshed) {
      // Retry the original request
      response = await fetch(fullUrl, mergedOptions);

      if (response.status === 401) {
        // Second 401 — redirect to login
        if (typeof window !== "undefined") {
          window.location.href = "/login";
        }
        throw new ApiRequestError({
          code: "UNAUTHORIZED",
          message: "Session expired",
          status: 401,
        });
      }
    } else {
      // Refresh failed — redirect to login
      if (typeof window !== "undefined") {
        window.location.href = "/login";
      }
      throw new ApiRequestError({
        code: "UNAUTHORIZED",
        message: "Session expired",
        status: 401,
      });
    }
  }

  // Handle 403 — throw without retry
  if (response.status === 403) {
    const errorData = await response.json().catch(() => ({}));
    throw new ApiRequestError({
      code: "FORBIDDEN",
      message: errorData.message || "Access denied",
      status: 403,
      fieldErrors: errorData.fieldErrors,
    });
  }

  // Handle 5xx — normalize error
  if (response.status >= 500) {
    const errorData = await response.json().catch(() => ({}));
    throw new ApiRequestError({
      code: "SERVER_ERROR",
      message: errorData.message || "Internal server error",
      status: response.status,
    });
  }

  // Handle other error statuses
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new ApiRequestError({
      code: errorData.code || "REQUEST_FAILED",
      message: errorData.message || errorData.error || "Request failed",
      status: response.status,
      fieldErrors: errorData.fieldErrors,
    });
  }

  // Parse response
  const contentType = response.headers.get("content-type");
  if (contentType?.includes("application/json")) {
    return response.json() as Promise<T>;
  }

  return response.text() as unknown as T;
}

export { ApiRequestError };
