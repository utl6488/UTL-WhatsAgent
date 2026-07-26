"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { LoadingState } from "@/components/feedback/LoadingState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { useRoles, type Role } from "../hooks/useRoles";
import { useDeleteRole } from "../hooks/useDeleteRole";
import { useToastErrors } from "@/hooks/useToastErrors";
import { Pencil, Trash2, Shield } from "lucide-react";

interface RoleListProps {
  onEditRole: (role: Role) => void;
}

export function RoleList({ onEditRole }: RoleListProps) {
  const { data, isLoading, error, refetch } = useRoles();
  const deleteMutation = useDeleteRole();
  useToastErrors(deleteMutation.error, "Delete failed");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  if (isLoading) {
    return <LoadingState message="Loading roles..." />;
  }

  if (error) {
    return <ErrorState message="Failed to load roles" onRetry={() => refetch()} />;
  }

  if (!data?.data?.length) {
    return (
      <EmptyState
        icon={<Shield className="size-5" />}
        title="No roles found"
        description="Create a role to assign permissions to users."
      />
    );
  }

  // Check if there's only one owner-level role with users
  const ownerRoles = data.data.filter(
    (r) => r.name.toLowerCase() === "owner"
  );
  const isLastOwnerRole = ownerRoles.length <= 1;

  return (
    <div className="grid gap-3">
      {data.data.map((role) => {
        const isOwner = role.name.toLowerCase() === "owner";
        const cannotDelete = isOwner && isLastOwnerRole;

        return (
          <Card key={role.id} className="flex items-center justify-between p-4">
            <div className="flex items-center gap-3">
              <div className="flex size-9 items-center justify-center rounded-md bg-muted">
                <Shield className="size-4 text-muted-foreground" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium">{role.name}</span>
                  {role.isSystem && (
                    <Badge variant="secondary">System</Badge>
                  )}
                </div>
                <p className="text-xs text-muted-foreground">
                  {role.permissions.length} permissions · {role.userCount} users
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => onEditRole(role)}
                aria-label={`Edit ${role.name}`}
              >
                <Pencil className="size-4" />
              </Button>
              {cannotDelete ? (
                <Tooltip>
                  <TooltipTrigger
                    render={
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        disabled
                        aria-label="Cannot delete last owner role"
                      />
                    }
                  >
                    <Trash2 className="size-4" />
                  </TooltipTrigger>
                  <TooltipContent>
                    Cannot delete the last owner role
                  </TooltipContent>
                </Tooltip>
              ) : confirmDeleteId === role.id ? (
                <Button
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => {
                    deleteMutation.mutate(role.id, {
                      onSuccess: () => setConfirmDeleteId(null),
                    });
                  }}
                  disabled={deleteMutation.isPending}
                  aria-label={`Confirm delete ${role.name}`}
                  className="text-destructive hover:text-destructive"
                >
                  <Trash2 className="size-4" />
                </Button>
              ) : (
                <Button
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => setConfirmDeleteId(role.id)}
                  aria-label={`Delete ${role.name}`}
                >
                  <Trash2 className="size-4" />
                </Button>
              )}
            </div>
          </Card>
        );
      })}
    </div>
  );
}
