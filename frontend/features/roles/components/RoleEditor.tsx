"use client";

import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ScrollArea } from "@/components/ui/scroll-area";
import { RoleMatrix } from "./RoleMatrix";
import { useCreateRole } from "../hooks/useCreateRole";
import { useUpdateRole } from "../hooks/useUpdateRole";
import { useToastErrors } from "@/hooks/useToastErrors";
import { roleSchema, type RoleFormData } from "../schemas/role.schema";
import type { Role } from "../hooks/useRoles";

interface RoleEditorProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  role: Role | null;
}

export function RoleEditor({ open, onOpenChange, role }: RoleEditorProps) {
  const isEditing = !!role;

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    watch,
    formState: { errors },
  } = useForm<RoleFormData>({
    resolver: zodResolver(roleSchema),
    defaultValues: { name: "", description: "", permissions: [] },
  });

  const createMutation = useCreateRole();
  const updateMutation = useUpdateRole();
  useToastErrors(createMutation.error, "Create failed");
  useToastErrors(updateMutation.error, "Update failed");

  const selectedPermissions = watch("permissions");
  const isPending = createMutation.isPending || updateMutation.isPending;

  useEffect(() => {
    if (role) {
      reset({
        name: role.name,
        description: role.description ?? "",
        permissions: role.permissions,
      });
    } else {
      reset({ name: "", description: "", permissions: [] });
    }
  }, [role, reset]);

  const onSubmit = (data: RoleFormData) => {
    if (isEditing && role) {
      updateMutation.mutate(
        { id: role.id, data },
        {
          onSuccess: () => {
            onOpenChange(false);
          },
        }
      );
    } else {
      createMutation.mutate(data, {
        onSuccess: () => {
          reset();
          onOpenChange(false);
        },
      });
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{isEditing ? "Edit Role" : "Create Role"}</DialogTitle>
          <DialogDescription>
            {isEditing
              ? "Update the role name, description, and permissions."
              : "Define a new role with specific permissions."}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="role-name">Name</Label>
              <Input
                id="role-name"
                placeholder="e.g., Support Agent"
                {...register("name")}
                aria-invalid={!!errors.name}
              />
              {errors.name && (
                <p className="text-xs text-destructive">
                  {errors.name.message}
                </p>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="role-description">Description</Label>
              <Textarea
                id="role-description"
                placeholder="Optional description"
                rows={1}
                {...register("description")}
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label>Permissions</Label>
            <ScrollArea className="max-h-[360px]">
              <RoleMatrix
                selectedPermissions={selectedPermissions}
                onChange={(perms) => setValue("permissions", perms)}
              />
            </ScrollArea>
          </div>

          <DialogFooter>
            <Button type="submit" disabled={isPending}>
              {isPending
                ? "Saving..."
                : isEditing
                  ? "Save Changes"
                  : "Create Role"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
