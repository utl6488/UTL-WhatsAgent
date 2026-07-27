"use client";

import { useState, useRef, useCallback, type KeyboardEvent } from "react";
import { Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useSendMessage } from "../hooks/useSendMessage";
import type { ConversationDetail } from "../types";

interface ComposerProps {
  conversation: ConversationDetail;
}

/**
 * Message composer with Enter=send, Shift+Enter=newline.
 * Generates clientMessageId for optimistic send.
 * Disabled when conversation is in AI-only mode (no handoff active).
 */
export function Composer({ conversation }: ComposerProps) {
  const [message, setMessage] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const sendMessage = useSendMessage();

  const isDisabled = conversation.handler === "ai";

  const handleSend = useCallback(() => {
    const trimmed = message.trim();
    if (!trimmed || isDisabled) return;

    const clientMessageId = crypto.randomUUID();

    sendMessage.mutate({
      conversationId: conversation.id,
      content: trimmed,
      clientMessageId,
    });

    setMessage("");

    // Refocus textarea
    setTimeout(() => textareaRef.current?.focus(), 0);
  }, [message, isDisabled, conversation.id, sendMessage]);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="border-t border-border p-3">
      {isDisabled && (
        <p className="mb-2 text-center text-xs text-muted-foreground">
          AI is handling this conversation. Take over to reply manually.
        </p>
      )}
      <div className="flex items-end gap-2">
        <Textarea
          ref={textareaRef}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={
            isDisabled
              ? "Take over to reply..."
              : "Type a message... (Enter to send, Shift+Enter for new line)"
          }
          disabled={isDisabled}
          className="min-h-[40px] max-h-[120px] resize-none text-sm"
          rows={1}
          aria-label="Message input"
        />
        <Button
          size="icon"
          className="size-9 shrink-0"
          onClick={handleSend}
          disabled={isDisabled || !message.trim()}
          aria-label="Send message"
        >
          <Send className="size-4" />
        </Button>
      </div>
    </div>
  );
}
