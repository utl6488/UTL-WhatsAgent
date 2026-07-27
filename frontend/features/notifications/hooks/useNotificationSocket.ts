"use client";

import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useSocketEvent } from "@/lib/socket/hooks";
import { SOCKET_EVENTS } from "@/lib/socket/events";
import type { NotificationNewPayload } from "@/lib/socket/events";
import { qk } from "@/lib/query/keys";
import { useNotificationsStore } from "@/stores/notifications.store";
import type { Notification, NotificationsListResponse } from "../types";

// Notification types that trigger a sonner toast
const TOAST_TYPES = new Set(["handoff", "usage_alert", "system"]);

/**
 * Listen to realtime `notification:new` socket events.
 * - Prepends to the query cache.
 * - Increments the unread count in the store.
 * - Shows a sonner toast for important types.
 */
export function useNotificationSocket() {
  const queryClient = useQueryClient();
  const incrementUnread = useNotificationsStore((s) => s.incrementUnread);

  useSocketEvent(SOCKET_EVENTS.NOTIFICATION_NEW, (payload: NotificationNewPayload) => {
    const notification = payload.notification as Notification;

    // Prepend to query cache
    queryClient.setQueryData<NotificationsListResponse>(
      qk.notifications.list(),
      (old) => {
        if (!old) {
          return {
            notifications: [notification],
            total: 1,
            unreadCount: 1,
          };
        }
        return {
          ...old,
          notifications: [notification, ...old.notifications],
          total: old.total + 1,
          unreadCount: old.unreadCount + 1,
        };
      }
    );

    // Increment unread in store (drives badge)
    incrementUnread();

    // Toast for important notification types
    if (TOAST_TYPES.has(notification.type)) {
      toast(notification.title, {
        description: notification.body,
      });
    }
  });
}
