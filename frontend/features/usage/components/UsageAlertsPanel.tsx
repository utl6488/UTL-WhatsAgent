"use client";

import { useState } from "react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useUsageAlerts, type UsageAlert } from "../hooks/useUsageAlerts";
import { cn } from "@/lib/utils";
import { Bell, Plus, Trash2 } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export function UsageAlertsPanel() {
  const { data, isLoading, createAlert, deleteAlert } = useUsageAlerts();
  const [showForm, setShowForm] = useState(false);
  const [threshold, setThreshold] = useState("80");
  const [method, setMethod] = useState<"email" | "webhook">("email");
  const [target, setTarget] = useState("");

  const alerts: UsageAlert[] = data?.data ?? [];

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    createAlert.mutate(
      {
        threshold: Number(threshold),
        method,
        target,
        enabled: true,
      },
      {
        onSuccess: () => {
          setShowForm(false);
          setThreshold("80");
          setMethod("email");
          setTarget("");
        },
      }
    );
  };

  if (isLoading) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Usage Alerts</CardTitle>
        </CardHeader>
        <CardContent>
          <Skeleton className="h-24 w-full" />
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Bell className="size-4" />
          Usage Alerts
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {alerts.length === 0 && !showForm && (
          <p className="text-sm text-muted-foreground">
            No alerts configured. Add one to get notified when usage hits a
            threshold.
          </p>
        )}

        {/* Alert list */}
        <div className="space-y-2">
          {alerts.map((alert) => (
            <div
              key={alert.id}
              className={cn(
                "flex items-center justify-between rounded-md border px-3 py-2 text-sm"
              )}
            >
              <div className="flex items-center gap-3">
                <span className="font-medium">{alert.threshold}%</span>
                <span className="text-muted-foreground">
                  via {alert.method}
                </span>
                <span className="text-xs text-muted-foreground">
                  → {alert.target}
                </span>
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => deleteAlert.mutate(alert.id)}
                disabled={deleteAlert.isPending}
                aria-label={`Delete alert at ${alert.threshold}%`}
              >
                <Trash2 className="size-3.5" />
              </Button>
            </div>
          ))}
        </div>

        {/* Inline form */}
        {showForm && (
          <form
            onSubmit={handleSubmit}
            className="flex flex-col gap-3 rounded-md border p-3"
          >
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="alert-threshold"
                  className="mb-1 block text-xs font-medium"
                >
                  Threshold %
                </label>
                <Input
                  id="alert-threshold"
                  type="number"
                  min={1}
                  max={100}
                  value={threshold}
                  onChange={(e) => setThreshold(e.target.value)}
                  placeholder="80"
                />
              </div>
              <div>
                <label
                  htmlFor="alert-method"
                  className="mb-1 block text-xs font-medium"
                >
                  Method
                </label>
                <select
                  id="alert-method"
                  className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm"
                  value={method}
                  onChange={(e) =>
                    setMethod(e.target.value as "email" | "webhook")
                  }
                >
                  <option value="email">Email</option>
                  <option value="webhook">Webhook</option>
                </select>
              </div>
              <div>
                <label
                  htmlFor="alert-target"
                  className="mb-1 block text-xs font-medium"
                >
                  Target
                </label>
                <Input
                  id="alert-target"
                  type="text"
                  value={target}
                  onChange={(e) => setTarget(e.target.value)}
                  placeholder={
                    method === "email" ? "email@example.com" : "https://..."
                  }
                />
              </div>
            </div>
            <div className="flex gap-2">
              <Button
                type="submit"
                size="sm"
                disabled={createAlert.isPending || !target}
              >
                {createAlert.isPending ? "Saving..." : "Save Alert"}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setShowForm(false)}
              >
                Cancel
              </Button>
            </div>
          </form>
        )}

        {!showForm && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => setShowForm(true)}
          >
            <Plus className="mr-1.5 size-3.5" />
            Add Alert
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
