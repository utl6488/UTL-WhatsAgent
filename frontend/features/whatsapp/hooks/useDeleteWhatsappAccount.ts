"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";

export function useDeleteWhatsappAccount() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => endpoints.whatsapp.deleteAccount(id),
    onSuccess: () => {
      toast.success("WhatsApp account deleted");
      queryClient.invalidateQueries({ queryKey: qk.whatsapp.all });
    },
    onError: () => {
      toast.error("Failed to delete WhatsApp account");
    },
  });
}
