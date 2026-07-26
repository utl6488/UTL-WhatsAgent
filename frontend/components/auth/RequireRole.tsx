"use client";

import { type ReactNode } from "react";
import { useAuthStore } from "@/stores/auth.store";
import { hasRole } from "@/lib/auth/permissions";

interface RequireRoleProps {
  role: string;
  children: ReactNode;
  fallback?: ReactNode;
}

/**
 * Role-gating component.
 * Renders children only if the current user has the required role level or above.
 */
export function RequireRole({ role, children, fallback = null }: RequireRoleProps) {
  const roles = useAuthStore((state) => state.roles);
  const isHydrated = useAuthStore((state) => state.isHydrated);

  if (!isHydrated) return null;

  if (hasRole(roles, role)) {
    return <>{children}</>;
  }

  return <>{fallback}</>;
}
