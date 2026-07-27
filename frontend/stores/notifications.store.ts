"use client";

import { create } from "zustand";

// ---------------------------------------------------------------------------
// Notifications UI state store
// ---------------------------------------------------------------------------

interface NotificationsState {
  trayOpen: boolean;
  unreadCount: number;
}

interface NotificationsActions {
  setTrayOpen: (open: boolean) => void;
  incrementUnread: () => void;
  resetUnread: () => void;
  setUnreadCount: (count: number) => void;
}

export const useNotificationsStore = create<NotificationsState & NotificationsActions>()(
  (set) => ({
    trayOpen: false,
    unreadCount: 0,

    setTrayOpen: (open) => set({ trayOpen: open }),
    incrementUnread: () => set((state) => ({ unreadCount: state.unreadCount + 1 })),
    resetUnread: () => set({ unreadCount: 0 }),
    setUnreadCount: (count) => set({ unreadCount: count }),
  })
);
