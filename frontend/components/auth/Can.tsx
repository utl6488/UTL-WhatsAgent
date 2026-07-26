"use client";

import { type ReactNode } from "react";
import { useAuthStore } from "@/stores/auth.store";
import { hasPermission } from "@/lib/auth/permissions";

interface CanProps {
  action: string;
  children: ReactNode;
  fallback?: ReactNode;
}

/**
 * Permission-gating component.
 * Renders children only if the current user has the required permission.
 */
export function Can({ action, children, fallback = null }: CanProps) {
  const permissions = useAuthStore((state) => state.permissions);
  const isHydrated = useAuthStore((state) => state.isHydrated);

  if (!isHydrated) return null;

  if (hasPermission(permissions, action)) {
    return <>{children}</>;
  }

  return <>{fallback}</>;
}
