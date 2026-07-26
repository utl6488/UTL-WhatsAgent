"use client";

import { useEffect } from "react";
import { useTenantStore, type Membership } from "@/stores/tenant.store";

export interface UseCurrentTenantReturn {
  currentCompanyId: string | null;
  currentMembership: Membership | undefined;
  memberships: Membership[];
  switchTenant: (companyId: string) => void;
  isLoaded: boolean;
}

/**
 * Hook providing the current tenant context.
 * Calls hydrate() on mount if the store hasn't been loaded yet.
 */
export function useCurrentTenant(): UseCurrentTenantReturn {
  const currentCompanyId = useTenantStore((s) => s.currentCompanyId);
  const memberships = useTenantStore((s) => s.memberships);
  const isLoaded = useTenantStore((s) => s.isLoaded);
  const switchTenant = useTenantStore((s) => s.switchTenant);
  const hydrate = useTenantStore((s) => s.hydrate);

  useEffect(() => {
    if (!isLoaded) {
      hydrate();
    }
  }, [isLoaded, hydrate]);

  const currentMembership = memberships.find(
    (m) => m.companyId === currentCompanyId
  );

  return {
    currentCompanyId,
    currentMembership,
    memberships,
    switchTenant,
    isLoaded,
  };
}
