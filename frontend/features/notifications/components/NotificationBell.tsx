"use client";

import { Bell } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useNotificationsStore } from "@/stores/notifications.store";
import { useNotificationSocket } from "../hooks/useNotificationSocket";

/**
 * Bell icon button in the topbar.
 * Shows unread count badge and toggles the notification tray.
 */
export function NotificationBell() {
  const unreadCount = useNotificationsStore((s) => s.unreadCount);
  const trayOpen = useNotificationsStore((s) => s.trayOpen);
  const setTrayOpen = useNotificationsStore((s) => s.setTrayOpen);

  // Subscribe to socket events for live badge updates
  useNotificationSocket();

  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={`Notifications${unreadCount > 0 ? ` (${unreadCount} unread)` : ""}`}
      className="relative"
      onClick={() => setTrayOpen(!trayOpen)}
    >
      <Bell className="size-4" />
      {unreadCount > 0 && (
        <Badge
          variant="destructive"
          className="absolute -top-1 -right-1 flex size-[18px] items-center justify-center p-0 text-[10px]"
        >
          {unreadCount > 99 ? "99+" : unreadCount}
        </Badge>
      )}
    </Button>
  );
}
