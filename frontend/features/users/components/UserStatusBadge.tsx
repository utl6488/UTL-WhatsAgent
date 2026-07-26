"use client";

import { Badge } from "@/components/ui/badge";

interface UserStatusBadgeProps {
  status: "active" | "pending" | "inactive";
}

const statusConfig = {
  active: { label: "Active", variant: "default" as const },
  pending: { label: "Pending", variant: "secondary" as const },
  inactive: { label: "Inactive", variant: "outline" as const },
};

export function UserStatusBadge({ status }: UserStatusBadgeProps) {
  const config = statusConfig[status];
  return <Badge variant={config.variant}>{config.label}</Badge>;
}
