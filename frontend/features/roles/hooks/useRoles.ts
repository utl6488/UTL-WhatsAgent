"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface RolePermission {
  resource: string;
  actions: string[];
}

export interface Role {
  id: string;
  name: string;
  description?: string;
  permissions: string[];
  userCount: number;
  isSystem?: boolean;
  createdAt: string;
}

interface RolesResponse {
  data: Role[];
}

export function useRoles() {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery<RolesResponse>({
    queryKey: qk.roles.list(currentCompanyId ?? ""),
    queryFn: () => endpoints.roles.list() as Promise<RolesResponse>,
    enabled: !!currentCompanyId,
  });
}
