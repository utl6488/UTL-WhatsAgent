"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { apiFetch } from "@/lib/api/client";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { toast } from "sonner";

/**
 * Placeholder mutation for updating payment method.
 * In production, this would pass a Stripe PaymentMethod ID obtained
 * from Stripe Elements to the backend for attachment.
 */
export function useUpdatePaymentMethod() {
  const { currentCompanyId } = useCurrentTenant();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (paymentMethodId: string) =>
      apiFetch("/api/v1/billing/payment-method", {
        method: "POST",
        body: JSON.stringify({ paymentMethodId }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: qk.billing.summary(currentCompanyId ?? ""),
      });
      toast.success("Payment method updated");
    },
    onError: () => {
      toast.error("Failed to update payment method");
    },
  });
}
