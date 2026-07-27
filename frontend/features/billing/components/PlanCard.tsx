"use client";

import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useBillingSummary } from "../hooks/useBillingSummary";
import { CreditCard, Check } from "lucide-react";
import { cn } from "@/lib/utils";

interface PlanCardProps {
  onChangePlan: () => void;
}

export function PlanCard({ onChangePlan }: PlanCardProps) {
  const { data, isLoading } = useBillingSummary();

  if (isLoading) {
    return (
      <Card>
        <CardHeader>
          <Skeleton className="h-5 w-32" />
          <Skeleton className="h-4 w-48" />
        </CardHeader>
        <CardContent>
          <Skeleton className="h-20 w-full" />
        </CardContent>
      </Card>
    );
  }

  const summary = data?.data;
  if (!summary) return null;

  const statusColors: Record<string, string> = {
    active: "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200",
    trialing:
      "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200",
    past_due:
      "bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200",
    canceled: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <CreditCard className="size-4 text-muted-foreground" />
          <CardTitle>Current Plan</CardTitle>
        </div>
        <CardDescription>
          Manage your subscription and billing preferences
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-2xl font-semibold">
              {summary.currentPlan.name}
            </p>
            <p className="text-sm text-muted-foreground">
              ${summary.currentPlan.price}/{summary.currentPlan.interval === "monthly" ? "mo" : "yr"}
            </p>
          </div>
          <Badge
            className={cn(
              "text-xs",
              statusColors[summary.status] ?? ""
            )}
          >
            {summary.status.replace("_", " ")}
          </Badge>
        </div>

        <div className="space-y-1.5">
          <p className="text-xs font-medium text-muted-foreground uppercase">
            Included features
          </p>
          <ul className="space-y-1">
            {summary.currentPlan.features.map((feature) => (
              <li
                key={feature}
                className="flex items-center gap-2 text-sm"
              >
                <Check className="size-3.5 text-green-600" />
                {feature}
              </li>
            ))}
          </ul>
        </div>

        {summary.paymentMethod && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <CreditCard className="size-3.5" />
            <span>
              {summary.paymentMethod.brand} •••• {summary.paymentMethod.last4}
              {" "}(expires {summary.paymentMethod.expiryMonth}/{summary.paymentMethod.expiryYear})
            </span>
          </div>
        )}
      </CardContent>
      <CardFooter>
        <Button variant="outline" size="sm" onClick={onChangePlan}>
          Change Plan
        </Button>
      </CardFooter>
    </Card>
  );
}
