"use client";

import { useEffect } from "react";
import { toast } from "sonner";
import { normalizeApiError } from "@/lib/api/errors";

/**
 * Bridge React Query mutation errors to toast notifications.
 * Pass the `error` from useMutation and an optional prefix.
 */
export function useToastErrors(error: unknown, prefix?: string) {
  useEffect(() => {
    if (!error) return;

    const normalized = normalizeApiError(error);
    const message = prefix
      ? `${prefix}: ${normalized.message}`
      : normalized.message;

    toast.error(message);
  }, [error, prefix]);
}
