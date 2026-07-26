"use client";

import { create } from "zustand";

export interface AuthUser {
  id: string;
  email: string;
  name: string;
  avatar?: string;
}

interface AuthState {
  user: AuthUser | null;
  roles: string[];
  permissions: string[];
  isHydrated: boolean;
  isLoading: boolean;
}

interface AuthActions {
  hydrate: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  setSession: (data: {
    user: AuthUser;
    roles: string[];
    permissions: string[];
  }) => void;
  clear: () => void;
}

export const useAuthStore = create<AuthState & AuthActions>()((set, get) => ({
  user: null,
  roles: [],
  permissions: [],
  isHydrated: false,
  isLoading: false,

  hydrate: async () => {
    if (get().isHydrated) return;
    set({ isLoading: true });

    try {
      const res = await fetch("/api/auth/session");
      if (res.ok) {
        const data = await res.json();
        set({
          user: data.user,
          roles: data.roles,
          permissions: data.permissions,
          isHydrated: true,
          isLoading: false,
        });
      } else {
        set({ user: null, roles: [], permissions: [], isHydrated: true, isLoading: false });
      }
    } catch {
      set({ user: null, roles: [], permissions: [], isHydrated: true, isLoading: false });
    }
  },

  login: async (email: string, password: string) => {
    set({ isLoading: true });

    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });

    const data = await res.json();

    if (!res.ok) {
      set({ isLoading: false });
      throw new Error(data.error || "Login failed");
    }

    // After login, hydrate the session from the cookie
    set({ isLoading: false, isHydrated: false });
    await get().hydrate();
  },

  logout: async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    set({
      user: null,
      roles: [],
      permissions: [],
      isHydrated: false,
      isLoading: false,
    });
  },

  setSession: (data) => {
    set({
      user: data.user,
      roles: data.roles,
      permissions: data.permissions,
      isHydrated: true,
    });
  },

  clear: () => {
    set({
      user: null,
      roles: [],
      permissions: [],
      isHydrated: false,
      isLoading: false,
    });
  },
}));
