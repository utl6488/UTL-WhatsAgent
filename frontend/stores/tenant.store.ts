"use client";

import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface Membership {
  companyId: string;
  companyName: string;
  role: string;
}

interface TenantState {
  currentCompanyId: string | null;
  memberships: Membership[];
  isLoaded: boolean;
}

interface TenantActions {
  setMemberships: (memberships: Membership[]) => void;
  switchTenant: (companyId: string) => void;
  hydrate: () => void;
}

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const STORAGE_KEY = "utl-whatsagent-tenant";
const COOKIE_NAME = "x-tenant-id";

// ---------------------------------------------------------------------------
// Cookie helpers (client-side only, for SSR read use middleware/BFF)
// ---------------------------------------------------------------------------

function setCookie(name: string, value: string, days = 365) {
  if (typeof document === "undefined") return;
  const expires = new Date(Date.now() + days * 864e5).toUTCString();
  document.cookie = `${name}=${encodeURIComponent(value)};expires=${expires};path=/;SameSite=Lax`;
}

function getCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(
    new RegExp(`(?:^|; )${name}=([^;]*)`)
  );
  return match ? decodeURIComponent(match[1]) : null;
}

function removeCookie(name: string) {
  if (typeof document === "undefined") return;
  document.cookie = `${name}=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/`;
}

/** Clear tenant cookie (e.g., on logout). */
export function clearTenantCookie() {
  removeCookie(COOKIE_NAME);
}

// ---------------------------------------------------------------------------
// Event system for cross-module side effects (React Query cache clear, etc.)
// ---------------------------------------------------------------------------

type TenantSwitchListener = (companyId: string) => void;
const listeners: Set<TenantSwitchListener> = new Set();

/** Subscribe to tenant switch events. Returns an unsubscribe function. */
export function onTenantSwitch(listener: TenantSwitchListener) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function emitTenantSwitch(companyId: string) {
  listeners.forEach((fn) => fn(companyId));
}

// ---------------------------------------------------------------------------
// Store
// ---------------------------------------------------------------------------

export const useTenantStore = create<TenantState & TenantActions>()(
  persist(
    (set, get) => ({
      currentCompanyId: null,
      memberships: [],
      isLoaded: false,

      setMemberships: (memberships) => {
        set({ memberships });

        // Auto-select if user has only 1 membership
        if (memberships.length === 1) {
          const companyId = memberships[0].companyId;
          set({ currentCompanyId: companyId, isLoaded: true });
          setCookie(COOKIE_NAME, companyId);
        } else {
          // If current selection is invalid, clear it
          const current = get().currentCompanyId;
          const valid = memberships.some((m) => m.companyId === current);
          if (!valid && memberships.length > 0) {
            // Try to restore from cookie
            const cookieId = getCookie(COOKIE_NAME);
            const fromCookie = memberships.some(
              (m) => m.companyId === cookieId
            );
            if (fromCookie && cookieId) {
              set({ currentCompanyId: cookieId, isLoaded: true });
            } else {
              // Default to first membership
              const firstId = memberships[0].companyId;
              set({ currentCompanyId: firstId, isLoaded: true });
              setCookie(COOKIE_NAME, firstId);
            }
          } else {
            set({ isLoaded: true });
          }
        }
      },

      switchTenant: (companyId) => {
        const { memberships } = get();
        const valid = memberships.some((m) => m.companyId === companyId);
        if (!valid) return;

        set({ currentCompanyId: companyId });
        setCookie(COOKIE_NAME, companyId);
        emitTenantSwitch(companyId);
      },

      hydrate: () => {
        if (get().isLoaded) return;

        const cookieId = getCookie(COOKIE_NAME);
        if (cookieId) {
          const { memberships } = get();
          const valid = memberships.some((m) => m.companyId === cookieId);
          if (valid) {
            set({ currentCompanyId: cookieId, isLoaded: true });
            return;
          }
        }

        // If no cookie or invalid, mark as loaded (memberships may not be set yet)
        set({ isLoaded: true });
      },
    }),
    {
      name: STORAGE_KEY,
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({
        currentCompanyId: state.currentCompanyId,
        memberships: state.memberships,
      }),
    }
  )
);

// ---------------------------------------------------------------------------
// Module-level getter for non-React contexts (e.g., apiFetch)
// ---------------------------------------------------------------------------

/** Get the current tenant ID outside of React (reads directly from store). */
export function getTenantId(): string | null {
  return useTenantStore.getState().currentCompanyId;
}
