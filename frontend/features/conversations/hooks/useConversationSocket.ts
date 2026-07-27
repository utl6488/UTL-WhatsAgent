"use client";

import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useSocketEvent, useSocketEmit } from "@/lib/socket/hooks";
import { SOCKET_EVENTS, SOCKET_EMIT } from "@/lib/socket/events";
import type {
  MessageNewPayload,
  MessageStatusPayload,
  ConversationHandoffPayload,
} from "@/lib/socket/events";
import { qk } from "@/lib/query/keys";
import { useHandoffStore } from "@/stores/handoff.store";
import type { Message } from "../types";

/**
 * Socket event handlers for a specific conversation.
 * - Subscribes to conversation room on mount
 * - Listens to message:new → appends to cache
 * - Listens to message:status → patches message status
 * - Listens to conversation:handoff → updates handoff state
 * - Unsubscribes on unmount
 */
export function useConversationSocket(conversationId: string) {
  const queryClient = useQueryClient();
  const emit = useSocketEmit();
  const startHandoff = useHandoffStore((s) => s.startHandoff);
  const cancelHandoff = useHandoffStore((s) => s.cancelHandoff);

  // Subscribe / unsubscribe to conversation room
  useEffect(() => {
    if (!conversationId) return;

    emit(SOCKET_EMIT.CONVERSATION_SUBSCRIBE, { conversationId });

    return () => {
      emit(SOCKET_EMIT.CONVERSATION_UNSUBSCRIBE, { conversationId });
    };
  }, [conversationId, emit]);

  // Handle new messages — append directly to cache
  useSocketEvent(SOCKET_EVENTS.MESSAGE_NEW, (payload: MessageNewPayload) => {
    if (payload.conversationId !== conversationId) return;

    queryClient.setQueryData<{ messages: Message[] }>(
      qk.conversations.messages(conversationId),
      (old) => {
        if (!old) return { messages: [payload.message as Message] };

        // Avoid duplicates (e.g. from optimistic send)
        const exists = old.messages.some(
          (m) =>
            m.id === payload.message.id ||
            (payload.message.clientMessageId &&
              m.clientMessageId === payload.message.clientMessageId)
        );
        if (exists) {
          // Reconcile: replace optimistic with real
          return {
            messages: old.messages.map((m) =>
              (payload.message.clientMessageId &&
                m.clientMessageId === payload.message.clientMessageId) ||
              m.id === payload.message.id
                ? (payload.message as Message)
                : m
            ),
          };
        }

        return { messages: [...old.messages, payload.message as Message] };
      }
    );
  });

  // Handle message status updates
  useSocketEvent(SOCKET_EVENTS.MESSAGE_STATUS, (payload: MessageStatusPayload) => {
    if (payload.conversationId !== conversationId) return;

    queryClient.setQueryData<{ messages: Message[] }>(
      qk.conversations.messages(conversationId),
      (old) => {
        if (!old) return old;
        return {
          messages: old.messages.map((msg) => {
            if (
              msg.id === payload.messageId ||
              (payload.clientMessageId && msg.clientMessageId === payload.clientMessageId)
            ) {
              return { ...msg, status: payload.status };
            }
            return msg;
          }),
        };
      }
    );
  });

  // Handle handoff events
  useSocketEvent(SOCKET_EVENTS.CONVERSATION_HANDOFF, (payload: ConversationHandoffPayload) => {
    if (payload.conversationId !== conversationId) return;

    if (payload.mode === "agent") {
      startHandoff(conversationId);
    } else {
      cancelHandoff();
    }

    // Invalidate conversation detail to refresh handler info
    queryClient.invalidateQueries({
      queryKey: qk.conversations.detail(conversationId),
    });
  });
}
