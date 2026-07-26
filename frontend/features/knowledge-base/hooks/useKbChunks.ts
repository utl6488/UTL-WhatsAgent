"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import type { KbChunksResponse } from "../types";

export function useKbChunks(documentId: string) {
  return useQuery<KbChunksResponse>({
    queryKey: qk.kb.chunks(documentId),
    queryFn: () =>
      endpoints.knowledgeBase.chunks(documentId) as Promise<KbChunksResponse>,
    enabled: !!documentId,
  });
}
