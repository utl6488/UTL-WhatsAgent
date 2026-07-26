"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import type { InviteUserFormData } from "../schemas/invite.schema";

export function useInviteUser() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: InviteUserFormData) => endpoints.users.invite(data),
    onSuccess: () => {
      toast.success("Invitation sent successfully");
      queryClient.invalidateQueries({ queryKey: qk.users.all });
    },
  });
}
