"use client";

import { ArrowLeft, Bot, User, Phone } from "lucide-react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { HandoffButton } from "./HandoffButton";
import { AssignAgentPopover } from "./AssignAgentPopover";
import type { ConversationDetail } from "../types";

interface ConversationHeaderProps {
  conversation: ConversationDetail;
}

export function ConversationHeader({ conversation }: ConversationHeaderProps) {
  const router = useRouter();

  return (
    <div className="flex items-center gap-3 border-b border-border px-4 py-3">
      {/* Back button */}
      <Button
        variant="ghost"
        size="icon"
        className="size-8 shrink-0"
        onClick={() => router.push("/conversations")}
        aria-label="Back to conversations"
      >
        <ArrowLeft className="size-4" />
      </Button>

      {/* Customer info */}
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <h2 className="truncate text-sm font-semibold">
            {conversation.customerName || conversation.customerPhone}
          </h2>
          <Badge
            variant={conversation.status === "open" ? "default" : "secondary"}
            className="text-[10px]"
          >
            {conversation.status}
          </Badge>
        </div>
        <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Phone className="size-3" />
          <span>{conversation.customerPhone}</span>
          <span className="mx-1">·</span>
          <span
            className={cn(
              "inline-flex items-center gap-0.5",
              conversation.handler === "ai" ? "text-violet-600" : "text-blue-600"
            )}
          >
            {conversation.handler === "ai" ? (
              <Bot className="size-3" />
            ) : (
              <User className="size-3" />
            )}
            {conversation.handler === "ai"
              ? "AI handling"
              : conversation.assignedAgentName || "Agent handling"}
          </span>
        </div>
      </div>

      {/* Actions */}
      <div className="flex items-center gap-2">
        <HandoffButton conversation={conversation} />
        <AssignAgentPopover conversationId={conversation.id} />
      </div>
    </div>
  );
}
