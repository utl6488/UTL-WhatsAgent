"use client";

import { CheckCheck } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { useNotifications } from "../hooks/useNotifications";
import { useMarkAllRead } from "../hooks/useMarkAllRead";
import { useMarkNotificationRead } from "../hooks/useMarkNotificationRead";
import { NotificationList } from "./NotificationList";
import { NotificationPreferencesForm } from "./NotificationPreferencesForm";
import type { Notification } from "../types";

export function NotificationsPageClient() {
  const { data, isLoading } = useNotifications();
  const markAllRead = useMarkAllRead();
  const markRead = useMarkNotificationRead();

  const hasUnread = data?.notifications?.some((n) => !n.read) ?? false;

  function handleNotificationClick(notification: Notification) {
    if (!notification.read) {
      markRead.mutate(notification.id);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Notifications"
        description="Stay up to date with your workspace activity"
        actions={
          hasUnread ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => markAllRead.mutate()}
              disabled={markAllRead.isPending}
            >
              <CheckCheck className="mr-2 size-4" />
              Mark all read
            </Button>
          ) : undefined
        }
      />

      {/* Full notification list grouped by day */}
      <NotificationList
        notifications={data?.notifications}
        isLoading={isLoading}
        onNotificationClick={handleNotificationClick}
      />

      <Separator className="my-8" />

      {/* Preferences section */}
      <NotificationPreferencesForm />
    </div>
  );
}
