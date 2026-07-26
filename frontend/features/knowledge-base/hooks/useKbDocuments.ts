"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import type { KbDocumentsResponse } from "../types";

export function useKbDocuments() {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery<KbDocumentsResponse>({
    queryKey: qk.kb.documents(currentCompanyId ?? ""),
    queryFn: () =>
      endpoints.knowledgeBase.documents() as Promise<KbDocumentsResponse>,
    enabled: !!currentCompanyId,
  });
}
