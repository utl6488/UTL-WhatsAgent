"use client";

import { useState } from "react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { RoleList } from "./RoleList";
import { RoleEditor } from "./RoleEditor";
import type { Role } from "../hooks/useRoles";
import { Plus } from "lucide-react";

export function RolesPageClient() {
  const [editorOpen, setEditorOpen] = useState(false);
  const [selectedRole, setSelectedRole] = useState<Role | null>(null);

  const handleEditRole = (role: Role) => {
    setSelectedRole(role);
    setEditorOpen(true);
  };

  const handleCreateRole = () => {
    setSelectedRole(null);
    setEditorOpen(true);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Roles"
        description="Manage roles and their permission assignments."
        actions={
          <Button onClick={handleCreateRole}>
            <Plus className="size-4" />
            Create Role
          </Button>
        }
      />

      <RoleList onEditRole={handleEditRole} />

      <RoleEditor
        open={editorOpen}
        onOpenChange={setEditorOpen}
        role={selectedRole}
      />
    </div>
  );
}
