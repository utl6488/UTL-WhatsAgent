"use client";

import { cn } from "@/lib/utils";
import { Card, CardContent } from "@/components/ui/card";
import type { ServiceHealth } from "../hooks/useSystemHealth";

const statusColors = {
  healthy: "bg-green-500",
  degraded: "bg-yellow-500",
  down: "bg-red-500",
} as const;

interface ServiceStatusCardProps {
  service: ServiceHealth;
}

export function ServiceStatusCard({ service }: ServiceStatusCardProps) {
  return (
    <Card>
      <CardContent className="flex items-start gap-3">
        <div className="mt-1 flex items-center gap-2">
          <span
            className={cn(
              "inline-block size-2.5 rounded-full",
              statusColors[service.status]
            )}
            aria-label={`Status: ${service.status}`}
          />
        </div>
        <div className="flex flex-col gap-0.5">
          <span className="text-sm font-medium">{service.name}</span>
          <div className="flex items-center gap-3 text-xs text-muted-foreground">
            <span>{service.latencyMs}ms</span>
            <span>{service.uptimePercent.toFixed(2)}% uptime</span>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
