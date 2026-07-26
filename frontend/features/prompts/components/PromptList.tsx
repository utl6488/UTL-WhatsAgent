"use client";

import Link from "next/link";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/feedback/EmptyState";
import { LoadingState } from "@/components/feedback/LoadingState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { FileText, GitBranch } from "lucide-react";
import { usePrompts } from "../hooks/usePrompts";

export function PromptList() {
  const { data, isLoading, error } = usePrompts();

  if (isLoading) {
    return <LoadingState message="Loading prompts..." />;
  }

  if (error) {
    return <ErrorState message={error.message || "Failed to load prompts"} />;
  }

  const prompts = data?.data ?? [];

  if (prompts.length === 0) {
    return (
      <EmptyState
        icon={<FileText className="size-5" />}
        title="No prompts yet"
        description="Create your first prompt to customize your AI agent's behavior."
      />
    );
  }

  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {prompts.map((prompt) => (
        <Link key={prompt.id} href={`/prompts/${prompt.id}`}>
          <Card className="p-4 transition-colors hover:bg-muted/50 space-y-2 h-full">
            <div className="flex items-start justify-between gap-2">
              <h3 className="text-sm font-medium leading-tight line-clamp-1">
                {prompt.name}
              </h3>
              <Badge
                variant={
                  prompt.status === "published" ? "default" : "secondary"
                }
                className="shrink-0"
              >
                {prompt.status}
              </Badge>
            </div>
            {prompt.description && (
              <p className="text-xs text-muted-foreground line-clamp-2">
                {prompt.description}
              </p>
            )}
            <div className="flex items-center gap-3 text-xs text-muted-foreground pt-1">
              <span className="flex items-center gap-1">
                <GitBranch className="size-3" />
                {prompt.versionCount} version
                {prompt.versionCount !== 1 ? "s" : ""}
              </span>
              <span>
                Updated{" "}
                {new Date(prompt.updatedAt).toLocaleDateString()}
              </span>
            </div>
          </Card>
        </Link>
      ))}
    </div>
  );
}
