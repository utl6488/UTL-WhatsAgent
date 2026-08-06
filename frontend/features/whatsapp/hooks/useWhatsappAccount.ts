"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import type { WhatsAppAccount } from "./useWhatsappAccounts";

export function useWhatsappAccount(id: string | undefined) {
  return useQuery<WhatsAppAccount>({
    queryKey: qk.whatsapp.detail(id ?? ""),
    queryFn: () =>
      endpoints.whatsapp.getAccount(id!) as Promise<WhatsAppAccount>,
    enabled: !!id,
  });
}
