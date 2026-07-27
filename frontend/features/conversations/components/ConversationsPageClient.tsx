"use client";

import { Suspense } from "react";
import { PageHeader } from "@/components/layout/PageHeader";
import { ConversationFilters } from "./ConversationFilters";
import { ConversationList } from "./ConversationList";
import { LoadingState } from "@/components/feedback/LoadingState";

export function ConversationsPageClient() {
  return (
    <div className="flex h-full flex-col gap-4">
      <PageHeader
        title="Conversations"
        description="Monitor and manage customer conversations"
      />
      <Suspense fallback={<LoadingState message="Loading..." />}>
        <ConversationFilters />
        <div className="min-h-0 flex-1">
          <ConversationList />
        </div>
      </Suspense>
    </div>
  );
}
