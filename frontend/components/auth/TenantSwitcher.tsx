"use client";

import { useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { Building2, ChevronsUpDown } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

/**
 * TenantSwitcher — Command palette style company switcher.
 *
 * - Single membership: renders a static display (no dropdown).
 * - Multiple memberships: renders a searchable popover with all companies.
 */
export function TenantSwitcher() {
  const router = useRouter();
  const {
    currentCompanyId,
    currentMembership,
    memberships,
    switchTenant,
    isLoaded,
  } = useCurrentTenant();

  const [open, setOpen] = useState(false);

  const handleSelect = useCallback(
    (companyId: string) => {
      if (companyId === currentCompanyId) {
        setOpen(false);
        return;
      }

      switchTenant(companyId);

      // TODO: Clear React Query cache when installed (Phase 6+)
      // queryClient.clear();

      // TODO: Reconnect socket on tenant switch (Phase 9)

      // Reset navigation to home
      router.replace("/");
      setOpen(false);
    },
    [currentCompanyId, switchTenant, router]
  );

  // Not loaded yet — show skeleton-like placeholder
  if (!isLoaded) {
    return (
      <Button
        variant="outline"
        size="sm"
        className="hidden gap-2 sm:flex"
        disabled
        aria-label="Loading tenant"
      >
        <Building2 className="size-4" />
        <span className="max-w-[120px] truncate text-xs">Loading…</span>
      </Button>
    );
  }

  // No memberships — nothing to show
  if (memberships.length === 0) {
    return null;
  }

  // Single membership — static display, no popover
  if (memberships.length === 1) {
    const membership = memberships[0];
    return (
      <div className="hidden items-center gap-2 sm:flex">
        <Building2 className="size-4 text-muted-foreground" />
        <span className="max-w-[120px] truncate text-xs font-medium">
          {membership.companyName}
        </span>
        <Badge variant="secondary" className="text-[10px]">
          {membership.role}
        </Badge>
      </div>
    );
  }

  // Multiple memberships — full command palette switcher
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        render={
          <Button
            variant="outline"
            size="sm"
            className="hidden gap-2 sm:flex"
            aria-label="Switch tenant"
            aria-expanded={open}
          />
        }
      >
        <Building2 className="size-4" />
        <span className="max-w-[120px] truncate text-xs">
          {currentMembership?.companyName ?? "Select company"}
        </span>
        {currentMembership && (
          <Badge variant="secondary" className="text-[10px]">
            {currentMembership.role}
          </Badge>
        )}
        <ChevronsUpDown className="ml-1 size-3 opacity-50" />
      </PopoverTrigger>

      <PopoverContent className="w-64 p-0" align="end">
        <Command>
          <CommandInput placeholder="Search companies…" />
          <CommandList>
            <CommandEmpty>No company found.</CommandEmpty>
            <CommandGroup>
              {memberships.map((membership) => (
                <CommandItem
                  key={membership.companyId}
                  value={membership.companyName}
                  onSelect={() => handleSelect(membership.companyId)}
                  data-checked={
                    membership.companyId === currentCompanyId
                      ? "true"
                      : undefined
                  }
                >
                  <Building2 className="size-4 text-muted-foreground" />
                  <span className="flex-1 truncate">
                    {membership.companyName}
                  </span>
                  <Badge variant="secondary" className="text-[10px]">
                    {membership.role}
                  </Badge>
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
