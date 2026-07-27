"use client";

import { useMemo } from "react";
import { getDaysInMonth, getDate } from "date-fns";
import { StatCard } from "@/components/charts/StatCard";
import { useTokenUsage } from "../hooks/useTokenUsage";
import { cn } from "@/lib/utils";
import { AlertTriangle, DollarSign } from "lucide-react";

interface CostProjectionCardProps {
  budgetLimit?: number;
}

export function CostProjectionCard({
  budgetLimit = 500,
}: CostProjectionCardProps) {
  const { data } = useTokenUsage();

  const projection = useMemo(() => {
    const chartData = data?.data ?? [];
    if (chartData.length === 0) {
      return { currentSpend: 0, projected: 0 };
    }

    const totalCost = chartData.reduce((sum, d) => sum + d.cost, 0);
    const today = new Date();
    const dayOfMonth = getDate(today);
    const daysInMonth = getDaysInMonth(today);

    const dailyAverage = dayOfMonth > 0 ? totalCost / dayOfMonth : 0;
    const projected = dailyAverage * daysInMonth;

    return { currentSpend: totalCost, projected };
  }, [data]);

  const percentOfBudget = budgetLimit
    ? (projection.projected / budgetLimit) * 100
    : 0;
  const isOverBudget = percentOfBudget > 100;
  const isApproaching = percentOfBudget > 80 && !isOverBudget;

  return (
    <div className="space-y-3">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          value={`$${projection.currentSpend.toFixed(2)}`}
          label="Current month spend"
          icon={<DollarSign className="size-4" />}
        />
        <StatCard
          value={`$${projection.projected.toFixed(2)}`}
          label="Projected month-end"
          icon={<DollarSign className="size-4" />}
        />
        <StatCard
          value={`$${budgetLimit.toFixed(2)}`}
          label="Budget limit"
          icon={<DollarSign className="size-4" />}
        />
      </div>

      {(isApproaching || isOverBudget) && (
        <div
          className={cn(
            "flex items-center gap-2 rounded-lg border px-4 py-3 text-sm",
            isOverBudget
              ? "border-red-200 bg-red-50 text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200"
              : "border-yellow-200 bg-yellow-50 text-yellow-800 dark:border-yellow-900 dark:bg-yellow-950 dark:text-yellow-200"
          )}
          role="alert"
        >
          <AlertTriangle className="size-4 shrink-0" />
          <span>
            {isOverBudget
              ? `Projected spend exceeds budget by $${(projection.projected - budgetLimit).toFixed(2)}`
              : `Approaching budget limit (${percentOfBudget.toFixed(0)}% of budget)`}
          </span>
        </div>
      )}
    </div>
  );
}
