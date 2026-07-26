"use client";

import { useRouter } from "next/navigation";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Plus } from "lucide-react";
import { PromptList } from "./PromptList";

export function PromptsPageClient() {
  const router = useRouter();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Prompts"
        description="Manage your AI agent's system prompts and conversation templates"
        actions={
          <Button
            size="sm"
            onClick={() => {
              // In production, this would create a new prompt via API
              // and then navigate to the editor
              router.push("/prompts/new");
            }}
          >
            <Plus className="size-4" />
            New Prompt
          </Button>
        }
      />
      <PromptList />
    </div>
  );
}
