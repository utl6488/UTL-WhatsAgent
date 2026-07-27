"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface Invoice {
  id: string;
  date: string;
  description: string;
  amount: number;
  currency: string;
  status: "paid" | "pending" | "failed";
  pdfUrl?: string;
}

export function useInvoices() {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery({
    queryKey: qk.billing.invoices(currentCompanyId ?? ""),
    queryFn: () =>
      endpoints.billing.invoices() as Promise<{ data: Invoice[] }>,
    enabled: !!currentCompanyId,
  });
}
