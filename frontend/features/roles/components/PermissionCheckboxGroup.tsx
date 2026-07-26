"use client";

import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

interface PermissionCheckboxGroupProps {
  permissions: string[];
  selected: string[];
  onChange: (permission: string, checked: boolean) => void;
  disabled?: string[];
}

export function PermissionCheckboxGroup({
  permissions,
  selected,
  onChange,
  disabled = [],
}: PermissionCheckboxGroupProps) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      {permissions.map((permission) => {
        const action = permission.split(":")[1] ?? permission;
        const isChecked = selected.includes(permission);
        const isDisabled = disabled.includes(permission);

        return (
          <div key={permission} className="flex items-center gap-1.5">
            <Checkbox
              id={`perm-${permission}`}
              checked={isChecked}
              onCheckedChange={(checked) => onChange(permission, !!checked)}
              disabled={isDisabled}
              className={cn(isDisabled && "opacity-50 cursor-not-allowed")}
            />
            <Label
              htmlFor={`perm-${permission}`}
              className={cn(
                "text-xs capitalize",
                isDisabled && "opacity-50"
              )}
            >
              {action}
            </Label>
          </div>
        );
      })}
    </div>
  );
}
