"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";

export function useDisconnectWhatsappAccount() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => endpoints.whatsapp.logout(id),
    onSuccess: () => {
      toast.success("WhatsApp account disconnected");
      queryClient.invalidateQueries({ queryKey: qk.whatsapp.all });
    },
    onError: () => {
      toast.error("Failed to disconnect account");
    },
  });
}
