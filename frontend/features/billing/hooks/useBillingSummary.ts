"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface BillingPlan {
  id: string;
  name: string;
  price: number;
  interval: "monthly" | "yearly";
  features: string[];
}

export interface BillingSummary {
  currentPlan: BillingPlan;
  status: "active" | "past_due" | "canceled" | "trialing";
  nextBillingDate: string;
  paymentMethod?: {
    brand: string;
    last4: string;
    expiryMonth: number;
    expiryYear: number;
  };
}

export function useBillingSummary() {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery({
    queryKey: qk.billing.summary(currentCompanyId ?? ""),
    queryFn: () =>
      endpoints.billing.summary() as Promise<{ data: BillingSummary }>,
    enabled: !!currentCompanyId,
  });
}
