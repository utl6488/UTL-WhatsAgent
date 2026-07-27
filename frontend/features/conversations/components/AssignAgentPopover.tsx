"use client";

import { useState } from "react";
import { UserPlus } from "lucide-react";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { useAssignAgent } from "../hooks/useAssignAgent";
import type { Agent } from "../types";

interface AssignAgentPopoverProps {
  conversationId: string;
}

export function AssignAgentPopover({ conversationId }: AssignAgentPopoverProps) {
  const [open, setOpen] = useState(false);
  const { currentCompanyId } = useCurrentTenant();
  const assignAgent = useAssignAgent();

  const { data: usersData } = useQuery({
    queryKey: qk.users.list(currentCompanyId ?? ""),
    queryFn: async () => {
      const data = await endpoints.users.list();
      return data as { users: Agent[] };
    },
    enabled: open && !!currentCompanyId,
  });

  const agents = usersData?.users ?? [];

  const handleAssign = (agentId: string) => {
    assignAgent.mutate({ conversationId, agentId });
    setOpen(false);
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        className="inline-flex size-8 items-center justify-center rounded-md text-sm font-medium hover:bg-accent hover:text-accent-foreground"
        aria-label="Assign to agent"
      >
        <UserPlus className="size-4" />
      </PopoverTrigger>
      <PopoverContent className="w-56 p-2" align="end">
        <p className="mb-2 px-2 text-xs font-medium text-muted-foreground">
          Assign to agent
        </p>
        {agents.length === 0 ? (
          <p className="px-2 py-3 text-center text-xs text-muted-foreground">
            No agents available
          </p>
        ) : (
          <div className="flex flex-col gap-0.5">
            {agents.map((agent) => (
              <button
                key={agent.id}
                type="button"
                className="flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted"
                onClick={() => handleAssign(agent.id)}
              >
                <div className="flex size-6 items-center justify-center rounded-full bg-muted text-xs font-medium">
                  {agent.name?.charAt(0)?.toUpperCase() || "?"}
                </div>
                <span className="flex-1 truncate">{agent.name}</span>
                {agent.online && (
                  <span className="size-2 rounded-full bg-green-500" />
                )}
              </button>
            ))}
          </div>
        )}
      </PopoverContent>
    </Popover>
  );
}
