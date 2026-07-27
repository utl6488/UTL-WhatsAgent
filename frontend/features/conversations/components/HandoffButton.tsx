"use client";

import { Hand } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useHandoff } from "../hooks/useHandoff";
import type { ConversationDetail } from "../types";

interface HandoffButtonProps {
  conversation: ConversationDetail;
}

/**
 * Button to take over a conversation from AI.
 * Only shown when AI is currently handling.
 */
export function HandoffButton({ conversation }: HandoffButtonProps) {
  const handoff = useHandoff();

  if (conversation.handler === "agent") {
    return null;
  }

  return (
    <Button
      variant="outline"
      size="sm"
      className="gap-1.5 text-xs"
      onClick={() => handoff.mutate(conversation.id)}
      disabled={handoff.isPending}
    >
      <Hand className="size-3.5" />
      Take Over
    </Button>
  );
}
