"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import type { Message } from "../types";

interface SendMessageInput {
  conversationId: string;
  content: string;
  clientMessageId: string;
}

/**
 * Optimistic send mutation:
 * 1. Immediately adds a pending message to the cache
 * 2. On success: patches the message with real ID and "sent" status
 * 3. On error: marks the message as "failed" for retry
 */
export function useSendMessage() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ conversationId, content, clientMessageId }: SendMessageInput) => {
      const data = await endpoints.conversations.send(conversationId, {
        content,
        clientMessageId,
      });
      return data as Message;
    },

    onMutate: async ({ conversationId, content, clientMessageId }) => {
      // Cancel outgoing refetches
      await queryClient.cancelQueries({
        queryKey: qk.conversations.messages(conversationId),
      });

      // Snapshot previous data
      const previousMessages = queryClient.getQueryData<{ messages: Message[] }>(
        qk.conversations.messages(conversationId)
      );

      // Optimistically add pending message
      const optimisticMessage: Message = {
        id: clientMessageId,
        conversationId,
        content,
        sender: "agent",
        clientMessageId,
        timestamp: new Date().toISOString(),
        status: "pending",
      };

      queryClient.setQueryData<{ messages: Message[] }>(
        qk.conversations.messages(conversationId),
        (old) => ({
          messages: [...(old?.messages ?? []), optimisticMessage],
        })
      );

      return { previousMessages };
    },

    onError: (_error, { conversationId, clientMessageId }, context) => {
      // Mark message as failed instead of rolling back entirely
      queryClient.setQueryData<{ messages: Message[] }>(
        qk.conversations.messages(conversationId),
        (old) => {
          if (!old) return context?.previousMessages ?? { messages: [] };
          return {
            messages: old.messages.map((msg) =>
              msg.clientMessageId === clientMessageId
                ? { ...msg, status: "failed" as const }
                : msg
            ),
          };
        }
      );
    },

    onSuccess: (data, { conversationId, clientMessageId }) => {
      // Replace optimistic message with real server response
      queryClient.setQueryData<{ messages: Message[] }>(
        qk.conversations.messages(conversationId),
        (old) => {
          if (!old) return { messages: [data] };
          return {
            messages: old.messages.map((msg) =>
              msg.clientMessageId === clientMessageId ? data : msg
            ),
          };
        }
      );
    },
  });
}
