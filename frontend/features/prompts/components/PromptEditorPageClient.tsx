"use client";

import { useState, useCallback } from "react";
import { ArrowLeft, Upload } from "lucide-react";
import Link from "next/link";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/feedback/LoadingState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PromptEditor } from "./PromptEditor";
import { VersionSidebar } from "./VersionSidebar";
import { PromptVariablesPanel } from "./PromptVariablesPanel";
import { PromptPreviewPanel } from "./PromptPreviewPanel";
import { PublishDialog } from "./PublishDialog";
import { usePrompt } from "../hooks/usePrompt";
import { usePromptVersions } from "../hooks/usePromptVersions";
import type { PromptVersion } from "../types";

interface PromptEditorPageClientProps {
  promptId: string;
}

export function PromptEditorPageClient({
  promptId,
}: PromptEditorPageClientProps) {
  const { data: promptData, isLoading, error } = usePrompt(promptId);
  const { data: versionsData } = usePromptVersions(promptId);

  const [currentContent, setCurrentContent] = useState("");
  const [publishDialogOpen, setPublishDialogOpen] = useState(false);
  const [selectedVersion, setSelectedVersion] = useState<PromptVersion | null>(
    null
  );

  const versions = versionsData?.data ?? [];
  const latestVersion = versions[0];

  // Initialize content from latest version
  const editorContent = selectedVersion?.content ?? latestVersion?.content ?? "";

  const handleSelectVersion = useCallback((version: PromptVersion) => {
    setSelectedVersion(version);
    setCurrentContent(version.content);
  }, []);

  const handleContentChange = useCallback((content: string) => {
    setCurrentContent(content);
  }, []);

  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader title="Prompt Editor" />
        <LoadingState message="Loading prompt..." />
      </div>
    );
  }

  if (error || !promptData) {
    return (
      <div className="space-y-6">
        <PageHeader title="Prompt Editor" />
        <ErrorState message={error?.message ?? "Prompt not found"} />
      </div>
    );
  }

  const prompt = promptData.data;

  return (
    <div className="space-y-6">
      <PageHeader
        title={prompt.name}
        description={prompt.description}
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              render={<Link href="/prompts" />}
            >
              <ArrowLeft className="size-4" />
              Back
            </Button>
            <Button
              size="sm"
              onClick={() => setPublishDialogOpen(true)}
              disabled={!latestVersion}
            >
              <Upload className="size-4" />
              Publish
            </Button>
          </div>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_260px]">
        {/* Main editor area */}
        <div className="space-y-4">
          <PromptEditor
            promptId={promptId}
            initialContent={editorContent}
            onChange={handleContentChange}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <PromptVariablesPanel content={currentContent || editorContent} />
            <PromptPreviewPanel content={currentContent || editorContent} />
          </div>
        </div>

        {/* Right sidebar */}
        <aside>
          <VersionSidebar
            promptId={promptId}
            onSelectVersion={handleSelectVersion}
            activeVersionId={selectedVersion?.id ?? latestVersion?.id}
          />
        </aside>
      </div>

      <PublishDialog
        promptId={promptId}
        version={selectedVersion ?? latestVersion ?? null}
        open={publishDialogOpen}
        onOpenChange={setPublishDialogOpen}
      />
    </div>
  );
}
