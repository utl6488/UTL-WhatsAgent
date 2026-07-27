"use client";

import { Bot, User } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useReleaseHandoff } from "../hooks/useReleaseHandoff";
import { cn } from "@/lib/utils";
import type { ConversationDetail } from "../types";

interface HandoffBannerProps {
  conversation: ConversationDetail;
}

/**
 * Shows when conversation is in handoff state.
 * Displays current handler and a release button.
 */
export function HandoffBanner({ conversation }: HandoffBannerProps) {
  const releaseHandoff = useReleaseHandoff();
  const isAgent = conversation.handler === "agent";

  return (
    <div
      className={cn(
        "flex items-center justify-between border-b px-4 py-2 text-xs",
        isAgent
          ? "border-blue-200 bg-blue-50 text-blue-800 dark:border-blue-800 dark:bg-blue-950/30 dark:text-blue-200"
          : "border-violet-200 bg-violet-50 text-violet-800 dark:border-violet-800 dark:bg-violet-950/30 dark:text-violet-200"
      )}
    >
      <span className="flex items-center gap-1.5">
        {isAgent ? (
          <>
            <User className="size-3.5" />
            You are handling this conversation
          </>
        ) : (
          <>
            <Bot className="size-3.5" />
            AI is handling this conversation
          </>
        )}
      </span>
      {isAgent && (
        <Button
          variant="ghost"
          size="sm"
          className="h-6 px-2 text-xs text-blue-700 hover:text-blue-900 dark:text-blue-300 dark:hover:text-blue-100"
          onClick={() => releaseHandoff.mutate(conversation.id)}
          disabled={releaseHandoff.isPending}
        >
          Release to AI
        </Button>
      )}
    </div>
  );
}
