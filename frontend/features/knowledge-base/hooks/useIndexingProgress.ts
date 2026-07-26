"use client";

import { useQuery } from "@tanstack/react-query";
import { endpoints } from "@/lib/api/endpoints";
import type { KbDocument } from "../types";

/**
 * Polls the document detail every 5 seconds when status is 'indexing'.
 * TODO: Replace with socket event in Phase 9.
 */
export function useIndexingProgress(documentId: string) {
  const { data, isLoading } = useQuery<KbDocument>({
    queryKey: ["kb", "indexing-progress", documentId],
    queryFn: () =>
      endpoints.knowledgeBase.detail(documentId) as Promise<KbDocument>,
    enabled: !!documentId,
    refetchInterval: (query) => {
      const doc = query.state.data;
      return doc?.status === "indexing" ? 5000 : false;
    },
  });

  return {
    isIndexing: data?.status === "indexing",
    progress: undefined as number | undefined, // TODO: backend to provide progress percentage
    status: data?.status,
    isLoading,
  };
}
