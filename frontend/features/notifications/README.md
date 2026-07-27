# Notifications Feature

Real-time notification system with bell icon, tray popover, full-page history, and user preferences.

## Structure

```
notifications/
  components/
    NotificationBell.tsx         # Topbar bell icon with unread badge
    NotificationTray.tsx         # Popover showing recent 20 notifications
    NotificationList.tsx         # Full-page list grouped by day
    NotificationItem.tsx         # Single notification row (presentational)
    NotificationPreferencesForm.tsx  # Per-event-type channel toggles
    NotificationsPageClient.tsx  # Full page client wrapper
  hooks/
    useNotifications.ts          # Query: fetch notification list
    useMarkNotificationRead.ts   # Mutation: mark single read (optimistic)
    useMarkAllRead.ts            # Mutation: mark all read (optimistic)
    useNotificationPreferences.ts # Query + mutation for preferences
    useNotificationSocket.ts     # Socket listener for live updates
  types/
    index.ts                     # Notification, NotificationType, etc.
```

## Store

`stores/notifications.store.ts` — UI-only state:
- `trayOpen` — controls popover visibility
- `unreadCount` — drives badge, synced from query + socket

## Realtime

Listens to `notification:new` via socket. On receive:
1. Prepends to React Query cache
2. Increments unread badge
3. Shows sonner toast for important types (handoff, usage_alert, system)
