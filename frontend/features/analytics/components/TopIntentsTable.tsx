"use client";

import { ChartCard } from "@/components/charts/ChartCard";
import { EmptyState } from "@/components/feedback/EmptyState";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { TrendingDown, TrendingUp } from "lucide-react";
import { useTopIntents, type IntentStat } from "../hooks/useTopIntents";
import { ExportButton } from "./ExportButton";

interface TopIntentsTableProps {
  range: { from: string; to: string };
}

export function TopIntentsTable({ range }: TopIntentsTableProps) {
  const { data, isLoading } = useTopIntents(range);
  const intents = (data as IntentStat[] | undefined) ?? [];

  return (
    <ChartCard
      title="Top Intents"
      description="Most detected customer intents"
      loading={isLoading}
      action={
        intents.length > 0 ? (
          <ExportButton
            data={intents as unknown as Record<string, unknown>[]}
            filename="top-intents"
            columns={{
              name: "Intent",
              count: "Count",
              percentage: "% of Total",
              trend: "Trend %",
            }}
          />
        ) : undefined
      }
    >
      {intents.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Intent</TableHead>
              <TableHead className="text-right">Count</TableHead>
              <TableHead className="text-right">% of Total</TableHead>
              <TableHead className="text-right">Trend</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {intents.slice(0, 20).map((intent) => (
              <TableRow key={intent.name}>
                <TableCell>
                  <Badge variant="secondary">{intent.name}</Badge>
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {intent.count.toLocaleString()}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {intent.percentage.toFixed(1)}%
                </TableCell>
                <TableCell className="text-right">
                  <span
                    className={`inline-flex items-center gap-0.5 text-xs font-medium ${
                      intent.trend >= 0 ? "text-green-600" : "text-red-600"
                    }`}
                  >
                    {intent.trend >= 0 ? (
                      <TrendingUp className="size-3" />
                    ) : (
                      <TrendingDown className="size-3" />
                    )}
                    {intent.trend >= 0 ? "+" : ""}
                    {intent.trend}%
                  </span>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : (
        <EmptyState
          title="No intents detected"
          description="No intents data available for this period."
        />
      )}
    </ChartCard>
  );
}
