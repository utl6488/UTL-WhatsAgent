"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface User {
  id: string;
  name: string;
  email: string;
  role: string;
  status: "active" | "pending" | "inactive";
  createdAt: string;
}

interface UsersResponse {
  data: User[];
  total: number;
  page: number;
  pageSize: number;
}

export function useUsers(params?: Record<string, string>) {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery<UsersResponse>({
    queryKey: qk.users.list(currentCompanyId ?? ""),
    queryFn: () => endpoints.users.list(params) as Promise<UsersResponse>,
    enabled: !!currentCompanyId,
  });
}
