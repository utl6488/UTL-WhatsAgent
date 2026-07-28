"use client";

import { useState } from "react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Plus } from "lucide-react";
import { PromptList } from "./PromptList";
import { CreatePromptDialog } from "./CreatePromptDialog";

export function PromptsPageClient() {
  const [createOpen, setCreateOpen] = useState(false);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Prompts"
        description="Manage your AI agent's system prompts and conversation templates"
        actions={
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <Plus className="size-4" />
            New Prompt
          </Button>
        }
      />
      <PromptList />
      <CreatePromptDialog open={createOpen} onOpenChange={setCreateOpen} />
    </div>
  );
}
