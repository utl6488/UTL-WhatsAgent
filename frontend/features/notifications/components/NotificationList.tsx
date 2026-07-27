"use client";

import { useMemo } from "react";
import { Loader2 } from "lucide-react";
import { EmptyState } from "@/components/feedback/EmptyState";
import { NotificationItem } from "./NotificationItem";
import type { Notification } from "../types";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function getDateGroupLabel(dateStr: string): string {
  const date = new Date(dateStr);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);

  const isSameDay = (a: Date, b: Date) =>
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate();

  if (isSameDay(date, today)) return "Today";
  if (isSameDay(date, yesterday)) return "Yesterday";
  return date.toLocaleDateString(undefined, {
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}

interface GroupedNotifications {
  label: string;
  notifications: Notification[];
}

function groupByDay(notifications: Notification[]): GroupedNotifications[] {
  const groups: Map<string, Notification[]> = new Map();

  for (const n of notifications) {
    const label = getDateGroupLabel(n.createdAt);
    const existing = groups.get(label);
    if (existing) {
      existing.push(n);
    } else {
      groups.set(label, [n]);
    }
  }

  return Array.from(groups.entries()).map(([label, items]) => ({
    label,
    notifications: items,
  }));
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

interface NotificationListProps {
  notifications: Notification[] | undefined;
  isLoading: boolean;
  onNotificationClick: (notification: Notification) => void;
}

export function NotificationList({
  notifications,
  isLoading,
  onNotificationClick,
}: NotificationListProps) {
  const grouped = useMemo(
    () => groupByDay(notifications ?? []),
    [notifications]
  );

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12">
        <Loader2 className="size-6 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (!notifications || notifications.length === 0) {
    return (
      <EmptyState
        title="No notifications"
        description="You're all caught up. New notifications will appear here."
      />
    );
  }

  return (
    <div className="space-y-6">
      {grouped.map((group) => (
        <div key={group.label}>
          <h3 className="mb-2 px-3 text-xs font-medium uppercase tracking-wider text-muted-foreground">
            {group.label}
          </h3>
          <div className="space-y-0.5">
            {group.notifications.map((notification) => (
              <NotificationItem
                key={notification.id}
                notification={notification}
                onClick={onNotificationClick}
              />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
