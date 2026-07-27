"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useNotificationsStore } from "@/stores/notifications.store";
import type { NotificationsListResponse } from "../types";

/**
 * Mark all notifications as read — optimistic update.
 */
export function useMarkAllRead() {
  const queryClient = useQueryClient();
  const resetUnread = useNotificationsStore((s) => s.resetUnread);
  const setUnreadCount = useNotificationsStore((s) => s.setUnreadCount);

  return useMutation({
    mutationFn: async () => {
      return endpoints.notifications.markAllRead();
    },
    onMutate: async () => {
      await queryClient.cancelQueries({ queryKey: qk.notifications.list() });

      const previous = queryClient.getQueryData<NotificationsListResponse>(
        qk.notifications.list()
      );

      queryClient.setQueryData<NotificationsListResponse>(
        qk.notifications.list(),
        (old) => {
          if (!old) return old;
          return {
            ...old,
            notifications: old.notifications.map((n) => ({ ...n, read: true })),
            unreadCount: 0,
          };
        }
      );

      resetUnread();

      return { previous };
    },
    onError: (_err, _vars, context) => {
      if (context?.previous) {
        queryClient.setQueryData(qk.notifications.list(), context.previous);
        setUnreadCount(context.previous.unreadCount);
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: qk.notifications.list() });
    },
  });
}
