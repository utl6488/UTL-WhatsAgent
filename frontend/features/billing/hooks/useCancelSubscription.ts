"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { apiFetch } from "@/lib/api/client";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { toast } from "sonner";

/**
 * Pessimistic cancellation mutation.
 * Requires explicit confirmation in the UI before calling.
 */
export function useCancelSubscription() {
  const { currentCompanyId } = useCurrentTenant();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/billing/cancel", { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: qk.billing.summary(currentCompanyId ?? ""),
      });
      toast.success("Subscription cancelled");
    },
    onError: () => {
      toast.error("Failed to cancel subscription. Please try again.");
    },
  });
}
