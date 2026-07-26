"use client";

import { useState, Suspense } from "react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { UserTable } from "./UserTable";
import { InviteUserDialog } from "./InviteUserDialog";
import { EditUserDrawer } from "./EditUserDrawer";
import type { User } from "../hooks/useUsers";
import { UserPlus } from "lucide-react";

export function UsersPageClient() {
  const [inviteOpen, setInviteOpen] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [selectedUser, setSelectedUser] = useState<User | null>(null);

  const handleEditUser = (user: User) => {
    setSelectedUser(user);
    setEditOpen(true);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Users"
        description="Manage team members and their roles."
        actions={
          <Button onClick={() => setInviteOpen(true)}>
            <UserPlus className="size-4" />
            Invite User
          </Button>
        }
      />

      <Suspense fallback={<div className="py-8 text-center text-sm text-muted-foreground">Loading...</div>}>
        <UserTable onEditUser={handleEditUser} />
      </Suspense>

      <InviteUserDialog open={inviteOpen} onOpenChange={setInviteOpen} />
      <EditUserDrawer
        open={editOpen}
        onOpenChange={setEditOpen}
        user={selectedUser}
      />
    </div>
  );
}
