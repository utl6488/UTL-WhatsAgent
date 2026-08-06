"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";

export interface CreateWhatsAppAccountData {
  display_name: string;
  channel_type: "cloud_api" | "qr_web";
  phone_number_id?: string;
  waba_id?: string;
  access_token?: string;
  risk_ack_at?: string;
}

export function useCreateWhatsappAccount() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: CreateWhatsAppAccountData) =>
      endpoints.whatsapp.createAccount(data),
    onSuccess: () => {
      toast.success("WhatsApp account created");
      queryClient.invalidateQueries({ queryKey: qk.whatsapp.all });
    },
    onError: () => {
      toast.error("Failed to create WhatsApp account");
    },
  });
}
