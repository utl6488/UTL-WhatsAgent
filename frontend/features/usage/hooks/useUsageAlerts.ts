"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { toast } from "sonner";

export interface UsageAlert {
  id: string;
  threshold: number;
  method: "email" | "webhook";
  target: string;
  enabled: boolean;
}

export function useUsageAlerts() {
  const { currentCompanyId } = useCurrentTenant();
  const queryClient = useQueryClient();

  const query = useQuery({
    queryKey: qk.usage.alerts(currentCompanyId ?? ""),
    queryFn: () =>
      endpoints.usage.alerts() as Promise<{ data: UsageAlert[] }>,
    enabled: !!currentCompanyId,
  });

  const createAlert = useMutation({
    mutationFn: (alert: Omit<UsageAlert, "id">) =>
      endpoints.usage.updateAlerts({ action: "create", alert }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: qk.usage.alerts(currentCompanyId ?? ""),
      });
      toast.success("Alert created");
    },
    onError: () => {
      toast.error("Failed to create alert");
    },
  });

  const updateAlert = useMutation({
    mutationFn: (alert: UsageAlert) =>
      endpoints.usage.updateAlerts({ action: "update", alert }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: qk.usage.alerts(currentCompanyId ?? ""),
      });
      toast.success("Alert updated");
    },
    onError: () => {
      toast.error("Failed to update alert");
    },
  });

  const deleteAlert = useMutation({
    mutationFn: (alertId: string) =>
      endpoints.usage.updateAlerts({ action: "delete", alertId }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: qk.usage.alerts(currentCompanyId ?? ""),
      });
      toast.success("Alert deleted");
    },
    onError: () => {
      toast.error("Failed to delete alert");
    },
  });

  return {
    ...query,
    createAlert,
    updateAlert,
    deleteAlert,
  };
}
