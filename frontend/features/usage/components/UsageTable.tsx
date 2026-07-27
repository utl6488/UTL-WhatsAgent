"use client";

import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { ChartCard } from "@/components/charts/ChartCard";
import { cn } from "@/lib/utils";
import { ArrowUpDown } from "lucide-react";
import { Button } from "@/components/ui/button";

interface UsageRow {
  name: string;
  tokens: number;
  cost: number;
  percentage: number;
}

type SortKey = "name" | "tokens" | "cost" | "percentage";
type SortDir = "asc" | "desc";

function SortHeader({
  label,
  column,
  sortKey,
  onSort,
}: {
  label: string;
  column: SortKey;
  sortKey: SortKey;
  onSort: (key: SortKey) => void;
}) {
  return (
    <Button
      variant="ghost"
      size="sm"
      className="-ml-3 h-8 font-medium"
      onClick={() => onSort(column)}
    >
      {label}
      <ArrowUpDown
        className={cn(
          "ml-1 size-3",
          sortKey === column ? "opacity-100" : "opacity-40"
        )}
      />
    </Button>
  );
}

export function UsageTable() {
  const { currentCompanyId } = useCurrentTenant();
  const [sortKey, setSortKey] = useState<SortKey>("tokens");
  const [sortDir, setSortDir] = useState<SortDir>("desc");

  const { data, isLoading } = useQuery({
    queryKey: qk.usage.cost(currentCompanyId ?? ""),
    queryFn: () =>
      endpoints.usage.cost() as Promise<{ data: UsageRow[] }>,
    enabled: !!currentCompanyId,
  });

  const rows = useMemo(() => {
    const items: UsageRow[] = data?.data ?? [];
    return [...items].sort((a, b) => {
      const aVal = a[sortKey];
      const bVal = b[sortKey];
      if (typeof aVal === "string" && typeof bVal === "string") {
        return sortDir === "asc"
          ? aVal.localeCompare(bVal)
          : bVal.localeCompare(aVal);
      }
      return sortDir === "asc"
        ? (aVal as number) - (bVal as number)
        : (bVal as number) - (aVal as number);
    });
  }, [data, sortKey, sortDir]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
  };

  return (
    <ChartCard
      title="Usage Breakdown"
      description="Usage per user or feature"
      loading={isLoading}
    >
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b text-left">
              <th className="pb-2">
                <SortHeader
                  label="Name"
                  column="name"
                  sortKey={sortKey}
                  onSort={toggleSort}
                />
              </th>
              <th className="pb-2 text-right">
                <SortHeader
                  label="Tokens"
                  column="tokens"
                  sortKey={sortKey}
                  onSort={toggleSort}
                />
              </th>
              <th className="pb-2 text-right">
                <SortHeader
                  label="Cost"
                  column="cost"
                  sortKey={sortKey}
                  onSort={toggleSort}
                />
              </th>
              <th className="pb-2 text-right">
                <SortHeader
                  label="% of Total"
                  column="percentage"
                  sortKey={sortKey}
                  onSort={toggleSort}
                />
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td
                  colSpan={4}
                  className="py-8 text-center text-muted-foreground"
                >
                  No usage data available
                </td>
              </tr>
            ) : (
              rows.map((row) => (
                <tr
                  key={row.name}
                  className="border-b last:border-0 hover:bg-muted/50"
                >
                  <td className="py-2.5 font-medium">{row.name}</td>
                  <td className="py-2.5 text-right tabular-nums">
                    {row.tokens.toLocaleString()}
                  </td>
                  <td className="py-2.5 text-right tabular-nums">
                    ${row.cost.toFixed(4)}
                  </td>
                  <td className="py-2.5 text-right tabular-nums">
                    {row.percentage.toFixed(1)}%
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </ChartCard>
  );
}
