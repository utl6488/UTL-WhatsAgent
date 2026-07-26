"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import type { RoleFormData } from "../schemas/role.schema";
import type { Role } from "./useRoles";

interface RolesResponse {
  data: Role[];
}

export function useUpdateRole() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: RoleFormData }) =>
      endpoints.roles.update(id, data),
    onMutate: async ({ id, data }) => {
      // Cancel outgoing refetches
      await queryClient.cancelQueries({ queryKey: qk.roles.all });

      // Snapshot previous value
      const previousRoles = queryClient.getQueriesData<RolesResponse>({
        queryKey: qk.roles.all,
      });

      // Optimistically update
      queryClient.setQueriesData<RolesResponse>(
        { queryKey: qk.roles.all },
        (old) => {
          if (!old) return old;
          return {
            ...old,
            data: old.data.map((role) =>
              role.id === id ? { ...role, ...data } : role
            ),
          };
        }
      );

      return { previousRoles };
    },
    onError: (_err, _vars, context) => {
      // Rollback on error
      if (context?.previousRoles) {
        for (const [queryKey, data] of context.previousRoles) {
          queryClient.setQueryData(queryKey, data);
        }
      }
      toast.error("Failed to update role");
    },
    onSuccess: () => {
      toast.success("Role updated successfully");
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: qk.roles.all });
    },
  });
}
