"use client";

import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";
import { ServiceStatusCard } from "./ServiceStatusCard";
import { useSystemHealth } from "../hooks/useSystemHealth";

const overallStatusStyles = {
  healthy: "text-green-600 dark:text-green-400",
  degraded: "text-yellow-600 dark:text-yellow-400",
  down: "text-red-600 dark:text-red-400",
} as const;

export function SystemHealthGrid() {
  const { data, isLoading } = useSystemHealth();

  if (isLoading) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-6 w-40" />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-20 rounded-md" />
          ))}
        </div>
      </div>
    );
  }

  if (!data) return null;

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <span className="text-sm font-medium">Overall Status:</span>
        <span
          className={cn(
            "text-sm font-semibold capitalize",
            overallStatusStyles[data.overall]
          )}
        >
          {data.overall}
        </span>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {data.services.map((service) => (
          <ServiceStatusCard key={service.name} service={service} />
        ))}
      </div>
    </div>
  );
}
