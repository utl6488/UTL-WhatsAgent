"use client";

import { useState } from "react";
import { useSocketEvent } from "@/lib/socket/hooks";
import { SOCKET_EVENTS } from "@/lib/socket/events";
import { cn } from "@/lib/utils";

/**
 * Animated typing indicator shown when someone is typing.
 * Listens to presence or typing events via socket (placeholder logic).
 */
export function TypingIndicator() {
  const [isTyping, setIsTyping] = useState(false);

  // Listen for typing events — placeholder: in a real implementation,
  // this would track per-conversation typing state with timeouts.
  // For now, we show based on a global "presence:agent" event placeholder.
  useSocketEvent(SOCKET_EVENTS.PRESENCE_AGENT, () => {
    // Placeholder — real implementation would handle typing per conversation
  });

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
