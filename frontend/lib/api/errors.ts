import { ApiRequestError } from "./client";

// ---------------------------------------------------------------------------
// Normalized error type
// ---------------------------------------------------------------------------

export interface ApiErrorData {
  code: string;
  message: string;
  status: number;
  fieldErrors?: Record<string, string>;
  requestId?: string;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/**
 * Normalize any thrown value into a consistent ApiErrorData shape.
 * Works with ApiRequestError from client.ts, generic Errors, and unknown values.
 */
export function normalizeApiError(error: unknown): ApiErrorData {
  if (error instanceof ApiRequestError) {
    return {
      code: error.code,
      message: error.message,
      status: error.status,
      fieldErrors: error.fieldErrors,
      requestId: error.requestId,
    };
  }

  if (error instanceof Error) {
    return {
      code: "UNKNOWN_ERROR",
      message: error.message,
      status: 0,
    };
  }

  return {
    code: "UNKNOWN_ERROR",
    message: typeof error === "string" ? error : "An unexpected error occurred",
    status: 0,
  };
}

/**
 * Type guard to check if a value matches the ApiErrorData shape.
 */
export function isApiError(error: unknown): error is ApiErrorData {
  return (
    typeof error === "object" &&
    error !== null &&
    "code" in error &&
    "message" in error &&
    "status" in error
  );
}
