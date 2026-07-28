"use client";

import { useState, useEffect, useRef } from "react";
import { useSocketEvent } from "@/lib/socket/hooks";
import { SOCKET_EVENTS } from "@/lib/socket/events";
import type { PresenceAgentPayload } from "@/lib/socket/events";
import { cn } from "@/lib/utils";

interface TypingIndicatorProps {
  conversationId?: string;
}

/**
 * Animated typing indicator shown when someone is typing.
 * Listens to typing socket events and auto-hides after 3 seconds of no activity.
 */
export function TypingIndicator({ conversationId }: TypingIndicatorProps) {
  const [isTyping, setIsTyping] = useState(false);
  const timeoutRef = useRef<NodeJS.Timeout | null>(null);

  // Listen for typing events
  useSocketEvent(SOCKET_EVENTS.PRESENCE_AGENT, (payload: PresenceAgentPayload) => {
    // Show typing indicator when agent is online/typing
    if (payload.online) {
      setIsTyping(true);

      // Auto-hide after 3 seconds
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
      timeoutRef.current = setTimeout(() => {
        setIsTyping(false);
      }, 3000);
    }
  });

  // Cleanup timeout on unmount
  useEffect(() => {
    return () => {
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
    };
  }, []);

  if (!isTyping) return null;

  return (
    <div className="flex items-center gap-2 px-1 py-2">
      <div className="flex items-center gap-1 rounded-full bg-muted px-3 py-2">
        <TypingDot delay="0ms" />
        <TypingDot delay="150ms" />
        <TypingDot delay="300ms" />
      </div>
    </div>
  );
}

function TypingDot({ delay }: { delay: string }) {
  return (
    <span
      className={cn(
        "block size-1.5 animate-bounce rounded-full bg-muted-foreground/60"
      )}
      style={{ animationDelay: delay }}
    />
  );
}
