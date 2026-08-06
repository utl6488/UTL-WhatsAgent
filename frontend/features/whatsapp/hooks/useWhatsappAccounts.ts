"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface WhatsAppAccount {
  id: string;
  display_name: string;
  phone: string | null;
  channel_type: "cloud_api" | "qr_web";
  status: "connected" | "disconnected" | "pairing" | "banned";
  paired_at: string | null;
  created_at: string;
}

interface WhatsAppAccountsResponse {
  data: WhatsAppAccount[];
  total: number;
}

export function useWhatsappAccounts(params?: Record<string, string>) {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery<WhatsAppAccountsResponse>({
    queryKey: qk.whatsapp.accounts(currentCompanyId ?? ""),
    queryFn: () =>
      endpoints.whatsapp.accounts(params) as Promise<WhatsAppAccountsResponse>,
    enabled: !!currentCompanyId,
  });
}
