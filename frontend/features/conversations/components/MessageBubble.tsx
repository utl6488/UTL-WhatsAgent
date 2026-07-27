"use client";

import { cn } from "@/lib/utils";
import { Check, CheckCheck, Clock, AlertCircle, RotateCw } from "lucide-react";
import { useSendMessage } from "../hooks/useSendMessage";
import type { Message, MessageStatus } from "../types";

interface MessageBubbleProps {
  message: Message;
}

/**
 * Message bubble with different styles for customer (left), agent (right),
 * and AI (right, different color). Shows status indicators.
 */
export function MessageBubble({ message }: MessageBubbleProps) {
  const sendMessage = useSendMessage();
  const isCustomer = message.sender === "customer";
  const isAi = message.sender === "ai";

  const handleRetry = () => {
    if (message.status === "failed" && message.clientMessageId) {
      sendMessage.mutate({
        conversationId: message.conversationId,
        content: message.content,
        clientMessageId: message.clientMessageId,
      });
    }
  };

  return (
    <div
      className={cn(
        "mb-2 flex",
        isCustomer ? "justify-start" : "justify-end"
      )}
    >
      <div
        className={cn(
          "relative max-w-[75%] rounded-2xl px-3.5 py-2",
          isCustomer
            ? "rounded-bl-md bg-muted text-foreground"
            : isAi
              ? "rounded-br-md bg-violet-100 text-violet-900 dark:bg-violet-900/40 dark:text-violet-100"
              : "rounded-br-md bg-primary text-primary-foreground"
        )}
      >
        {/* Sender label for AI messages */}
        {isAi && (
          <span className="mb-0.5 block text-[10px] font-medium opacity-70">
            AI
          </span>
        )}

        {/* Message content */}
        <p className="whitespace-pre-wrap text-sm leading-relaxed">
          {message.content}
        </p>

        {/* Footer: timestamp + status */}
        <div
          className={cn(
            "mt-1 flex items-center gap-1 text-[10px]",
            isCustomer ? "text-muted-foreground" : "opacity-70"
          )}
        >
          <span>
            {new Date(message.timestamp).toLocaleTimeString(undefined, {
              hour: "2-digit",
              minute: "2-digit",
            })}
          </span>
          {!isCustomer && (
            <StatusIcon status={message.status} />
          )}
        </div>

        {/* Retry button for failed messages */}
        {message.status === "failed" && !isCustomer && (
          <button
            type="button"
            onClick={handleRetry}
            className="mt-1 flex items-center gap-1 text-[10px] text-destructive hover:underline"
            aria-label="Retry sending message"
          >
            <RotateCw className="size-3" />
            Retry
          </button>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Status indicator icon
// ---------------------------------------------------------------------------

function StatusIcon({ status }: { status: MessageStatus }) {
  switch (status) {
    case "pending":
      return <Clock className="size-3" />;
    case "sent":
      return <Check className="size-3" />;
    case "delivered":
      return <CheckCheck className="size-3" />;
    case "read":
      return <CheckCheck className="size-3 text-blue-400" />;
    case "failed":
      return <AlertCircle className="size-3 text-destructive" />;
    default:
      return null;
  }
}
