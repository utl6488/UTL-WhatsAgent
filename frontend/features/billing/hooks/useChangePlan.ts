"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { toast } from "sonner";

export function useChangePlan() {
  const { currentCompanyId } = useCurrentTenant();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (planId: string) => endpoints.billing.updatePlan({ planId }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: qk.billing.summary(currentCompanyId ?? ""),
      });
      queryClient.invalidateQueries({
        queryKey: qk.billing.invoices(currentCompanyId ?? ""),
      });
      toast.success("Plan updated successfully");
    },
    onError: () => {
      toast.error("Failed to change plan. Please try again.");
    },
  });
}
