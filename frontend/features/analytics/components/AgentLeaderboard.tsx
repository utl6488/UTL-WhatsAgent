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
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { useAgentStats, type AgentStat } from "../hooks/useAgentStats";
import { ExportButton } from "./ExportButton";

interface AgentLeaderboardProps {
  range: { from: string; to: string };
}

export function AgentLeaderboard({ range }: AgentLeaderboardProps) {
  const { data, isLoading } = useAgentStats(range);
  const agents = (data as AgentStat[] | undefined) ?? [];

  // Sort by conversations handled descending
  const sortedAgents = [...agents].sort(
    (a, b) => b.conversationsHandled - a.conversationsHandled
  );

  return (
    <ChartCard
      title="Agent Leaderboard"
      description="Agent performance rankings"
      loading={isLoading}
      action={
        sortedAgents.length > 0 ? (
          <ExportButton
            data={sortedAgents as unknown as Record<string, unknown>[]}
            filename="agent-leaderboard"
            columns={{
              name: "Agent",
              conversationsHandled: "Conversations",
              avgResolutionTime: "Avg Resolution (min)",
              csatScore: "CSAT",
            }}
          />
        ) : undefined
      }
    >
      {sortedAgents.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Agent</TableHead>
              <TableHead className="text-right">Conversations</TableHead>
              <TableHead className="text-right">Avg Resolution</TableHead>
              <TableHead className="text-right">CSAT</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sortedAgents.map((agent) => (
              <TableRow key={agent.id}>
                <TableCell>
                  <div className="flex items-center gap-2">
                    <Avatar className="size-6">
                      <AvatarFallback className="text-[10px]">
                        {agent.name
                          .split(" ")
                          .map((n) => n[0])
                          .join("")
                          .slice(0, 2)
                          .toUpperCase()}
                      </AvatarFallback>
                    </Avatar>
                    <span className="text-sm font-medium">{agent.name}</span>
                  </div>
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {agent.conversationsHandled.toLocaleString()}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {agent.avgResolutionTime}m
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {agent.csatScore}%
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : (
        <EmptyState
          title="No agent data"
          description="No agent performance data available for this period."
        />
      )}
    </ChartCard>
  );
}
