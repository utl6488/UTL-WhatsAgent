"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useNotificationsStore } from "@/stores/notifications.store";
import type { NotificationsListResponse } from "../types";

/**
 * Mark a single notification as read with optimistic update.
 */
export function useMarkNotificationRead() {
  const queryClient = useQueryClient();
  const setUnreadCount = useNotificationsStore((s) => s.setUnreadCount);

  return useMutation({
    mutationFn: async (notificationId: string) => {
      return endpoints.notifications.markRead(notificationId);
    },
    onMutate: async (notificationId) => {
      await queryClient.cancelQueries({ queryKey: qk.notifications.list() });

      const previous = queryClient.getQueryData<NotificationsListResponse>(
        qk.notifications.list()
      );

      queryClient.setQueryData<NotificationsListResponse>(
        qk.notifications.list(),
        (old) => {
          if (!old) return old;
          const updated = old.notifications.map((n) =>
            n.id === notificationId ? { ...n, read: true } : n
          );
          const newUnreadCount = updated.filter((n) => !n.read).length;
          setUnreadCount(newUnreadCount);
          return { ...old, notifications: updated, unreadCount: newUnreadCount };
        }
      );

      return { previous };
    },
    onError: (_err, _id, context) => {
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
