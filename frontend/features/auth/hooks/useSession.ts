"use client";

import { useEffect } from "react";
import { useAuthStore } from "@/stores/auth.store";

export function useSession() {
  const user = useAuthStore((state) => state.user);
  const roles = useAuthStore((state) => state.roles);
  const permissions = useAuthStore((state) => state.permissions);
  const isHydrated = useAuthStore((state) => state.isHydrated);
  const isLoading = useAuthStore((state) => state.isLoading);
  const hydrate = useAuthStore((state) => state.hydrate);

  useEffect(() => {
    if (!isHydrated) {
      hydrate();
    }
  }, [isHydrated, hydrate]);

  return {
    user,
    roles,
    permissions,
    isAuthenticated: !!user,
    isLoading: !isHydrated || isLoading,
  };
}
