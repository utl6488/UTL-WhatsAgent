"use client";

import Link from "next/link";
import { CheckCheck } from "lucide-react";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { useNotificationsStore } from "@/stores/notifications.store";
import { useNotifications } from "../hooks/useNotifications";
import { useMarkAllRead } from "../hooks/useMarkAllRead";
import { useMarkNotificationRead } from "../hooks/useMarkNotificationRead";
import { NotificationItem } from "./NotificationItem";
import type { Notification } from "../types";

export function NotificationTray() {
  const trayOpen = useNotificationsStore((s) => s.trayOpen);
  const setTrayOpen = useNotificationsStore((s) => s.setTrayOpen);
  const { data } = useNotifications();
  const markAllRead = useMarkAllRead();
  const markRead = useMarkNotificationRead();

  // Show only the most recent 20 notifications in the tray
  const recentNotifications = data?.notifications?.slice(0, 20) ?? [];
  const hasUnread = recentNotifications.some((n) => !n.read);

  function handleNotificationClick(notification: Notification) {
    if (!notification.read) {
      markRead.mutate(notification.id);
    }
  }

  return (
    <Popover open={trayOpen} onOpenChange={setTrayOpen}>
      <PopoverTrigger
        nativeButton={false}
        render={<span className="hidden" aria-hidden />}
      />
      <PopoverContent
        align="end"
        side="bottom"
        sideOffset={8}
        className="w-[380px] p-0"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3">
          <h4 className="text-sm font-medium">Notifications</h4>
          {hasUnread && (
            <Button
              variant="ghost"
              size="sm"
              className="h-auto px-2 py-1 text-xs"
              onClick={() => markAllRead.mutate()}
              disabled={markAllRead.isPending}
            >
              <CheckCheck className="mr-1 size-3" />
              Mark all read
            </Button>
          )}
        </div>

        <Separator />

        {/* Notification list */}
        <ScrollArea className="max-h-[400px]">
          <div className="p-1">
            {recentNotifications.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm text-muted-foreground">
                No notifications yet
              </p>
            ) : (
              recentNotifications.map((notification) => (
                <NotificationItem
                  key={notification.id}
                  notification={notification}
                  onClick={handleNotificationClick}
                />
              ))
            )}
          </div>
        </ScrollArea>

        <Separator />

        {/* Footer */}
        <div className="p-2">
          <Link
            href="/notifications"
            className="block w-full rounded-md px-3 py-2 text-center text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
            onClick={() => setTrayOpen(false)}
          >
            View all notifications
          </Link>
        </div>
      </PopoverContent>
    </Popover>
  );
}
