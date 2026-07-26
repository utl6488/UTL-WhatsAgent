"use client";

import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "@/components/ui/table";
import { PermissionCheckboxGroup } from "./PermissionCheckboxGroup";
import { PERMISSIONS } from "@/lib/auth/permissions";

interface RoleMatrixProps {
  selectedPermissions: string[];
  onChange: (permissions: string[]) => void;
  disabledPermissions?: string[];
}

const RESOURCE_LABELS: Record<string, string> = {
  conversations: "Conversations",
  knowledgeBase: "Knowledge Base",
  prompts: "Prompts",
  aiSettings: "AI Settings",
  users: "Users",
  roles: "Roles",
  company: "Company",
  billing: "Billing",
  analytics: "Analytics",
  logs: "Logs",
  admin: "Admin",
};

export function RoleMatrix({
  selectedPermissions,
  onChange,
  disabledPermissions = [],
}: RoleMatrixProps) {
  const handlePermissionChange = (permission: string, checked: boolean) => {
    if (checked) {
      onChange([...selectedPermissions, permission]);
    } else {
      onChange(selectedPermissions.filter((p) => p !== permission));
    }
  };

  return (
    <div className="rounded-lg border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-[140px]">Resource</TableHead>
            <TableHead>Permissions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {Object.entries(PERMISSIONS).map(([resource, perms]) => {
            const permissionValues = Object.values(perms);
            return (
              <TableRow key={resource}>
                <TableCell className="font-medium">
                  {RESOURCE_LABELS[resource] ?? resource}
                </TableCell>
                <TableCell>
                  <PermissionCheckboxGroup
                    permissions={permissionValues}
                    selected={selectedPermissions}
                    onChange={handlePermissionChange}
                    disabled={disabledPermissions}
                  />
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}
