"use client";

import { useRef } from "react";
import { useSearchParams } from "next/navigation";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useRouter } from "next/navigation";
import { useConversations } from "../hooks/useConversations";
import { cn } from "@/lib/utils";
import { MessageSquare, Bot, User } from "lucide-react";
import { EmptyState } from "@/components/feedback/EmptyState";
import { LoadingState } from "@/components/feedback/LoadingState";
import type { Conversation, ConversationFilters as Filters } from "../types";

export function ConversationList() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const parentRef = useRef<HTMLDivElement>(null);

  const filters: Filters = {
    status: (searchParams.get("status") as Filters["status"]) || "all",
    assignee: searchParams.get("assignee") || undefined,
    search: searchParams.get("search") || undefined,
  };

  const { data, isLoading, error } = useConversations({ filters });
  const conversations = data?.conversations ?? [];

  const virtualizer = useVirtualizer({
    count: conversations.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 80,
    overscan: 10,
  });

  if (isLoading) {
    return <LoadingState message="Loading conversations..." />;
  }

  if (error) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
        Failed to load conversations. Please try again.
      </div>
    );
  }

  if (conversations.length === 0) {
    return (
      <EmptyState
        icon={<MessageSquare className="size-5" />}
        title="No conversations"
        description="Conversations will appear here once customers start messaging."
      />
    );
  }

  return (
    <div
      ref={parentRef}
      className="h-full overflow-y-auto rounded-lg border border-border"
    >
      <div
        style={{
          height: `${virtualizer.getTotalSize()}px`,
          width: "100%",
          position: "relative",
        }}
      >
        {virtualizer.getVirtualItems().map((virtualRow) => {
          const conversation = conversations[virtualRow.index];
          return (
            <ConversationRow
              key={conversation.id}
              conversation={conversation}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: "100%",
                height: `${virtualRow.size}px`,
                transform: `translateY(${virtualRow.start}px)`,
              }}
              onClick={() =>
                router.push(`/conversations/${conversation.id}`)
              }
            />
          );
        })}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// ConversationRow — individual item in the list
// ---------------------------------------------------------------------------

interface ConversationRowProps {
  conversation: Conversation;
  style: React.CSSProperties;
  onClick: () => void;
}

function ConversationRow({ conversation, style, onClick }: ConversationRowProps) {
  const timeAgo = formatRelativeTime(conversation.lastMessageAt);

  return (
    <button
      type="button"
      style={style}
      onClick={onClick}
      className={cn(
        "flex w-full items-center gap-3 border-b border-border px-4 py-3 text-left transition-colors hover:bg-muted/50",
        conversation.unreadCount > 0 && "bg-muted/30"
      )}
    >
      {/* Avatar placeholder */}
      <div className="flex size-10 shrink-0 items-center justify-center rounded-full bg-muted">
        <User className="size-5 text-muted-foreground" />
      </div>

      {/* Content */}
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate text-sm font-medium">
            {conversation.customerName || conversation.customerPhone}
          </span>
          <span className="shrink-0 text-xs text-muted-foreground">
            {timeAgo}
          </span>
        </div>
        <div className="flex items-center justify-between gap-2">
          <span className="truncate text-xs text-muted-foreground">
            {conversation.lastMessage || "No messages yet"}
          </span>
          <div className="flex shrink-0 items-center gap-1.5">
            {/* Handler badge */}
            <span
              className={cn(
                "inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 text-[10px] font-medium",
                conversation.handler === "ai"
                  ? "bg-violet-100 text-violet-700 dark:bg-violet-900/30 dark:text-violet-300"
                  : "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300"
              )}
            >
              {conversation.handler === "ai" ? (
                <Bot className="size-3" />
              ) : (
                <User className="size-3" />
              )}
              {conversation.handler === "ai" ? "AI" : "Agent"}
            </span>
            {/* Unread badge */}
            {conversation.unreadCount > 0 && (
              <span className="flex size-5 items-center justify-center rounded-full bg-primary text-[10px] font-bold text-primary-foreground">
                {conversation.unreadCount > 99
                  ? "99+"
                  : conversation.unreadCount}
              </span>
            )}
          </div>
        </div>
      </div>
    </button>
  );
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function formatRelativeTime(dateStr?: string): string {
  if (!dateStr) return "";
  const date = new Date(dateStr);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMin = Math.floor(diffMs / 60000);

  if (diffMin < 1) return "now";
  if (diffMin < 60) return `${diffMin}m`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours}h`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) return `${diffDays}d`;
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
