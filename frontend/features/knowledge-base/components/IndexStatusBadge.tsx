"use client";

import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import type { IndexStatus } from "../types";

const statusConfig: Record<
  IndexStatus,
  { label: string; className: string; pulse?: boolean }
> = {
  indexed: {
    label: "Indexed",
    className: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-400",
  },
  indexing: {
    label: "Indexing",
    className: "bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-400",
    pulse: true,
  },
  pending: {
    label: "Pending",
    className: "bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-400",
  },
  failed: {
    label: "Failed",
    className: "bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400",
  },
  stale: {
    label: "Stale",
    className: "bg-gray-100 text-gray-800 dark:bg-gray-900/30 dark:text-gray-400",
  },
};

interface IndexStatusBadgeProps {
  status: IndexStatus;
  className?: string;
}

export function IndexStatusBadge({ status, className }: IndexStatusBadgeProps) {
  const config = statusConfig[status];

  return (
    <Badge
      variant="outline"
      className={cn(
        "border-transparent",
        config.className,
        config.pulse && "animate-pulse",
        className
      )}
    >
      {config.label}
    </Badge>
  );
}
