"use client";

import { useAuthStore } from "@/stores/auth.store";
import { hasPermission } from "@/lib/auth/permissions";

/**
 * Hook to check if the current user has a specific permission.
 * Returns { allowed, loading }.
 */
export function usePermission(action: string) {
  const permissions = useAuthStore((state) => state.permissions);
  const isHydrated = useAuthStore((state) => state.isHydrated);

  return {
    allowed: isHydrated ? hasPermission(permissions, action) : false,
    loading: !isHydrated,
  };
}
