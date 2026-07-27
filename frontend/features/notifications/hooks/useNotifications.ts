"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useNotificationsStore } from "@/stores/notifications.store";
import type { NotificationsListResponse } from "../types";

/**
 * Fetch the notification list and sync the unread count to the store.
 */
export function useNotifications() {
  const setUnreadCount = useNotificationsStore((s) => s.setUnreadCount);

  return useQuery({
    queryKey: qk.notifications.list(),
    queryFn: async () => {
      const data = (await endpoints.notifications.list()) as NotificationsListResponse;
      setUnreadCount(data.unreadCount);
      return data;
    },
  });
}
