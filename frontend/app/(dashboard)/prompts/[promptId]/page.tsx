import type { Metadata } from "next";
import { PromptEditorPageClient } from "@/features/prompts/components/PromptEditorPageClient";

export const metadata: Metadata = {
  title: "Prompt Editor",
};

export default async function PromptEditorPage({
  params,
}: {
  params: Promise<{ promptId: string }>;
}) {
  const { promptId } = await params;
  return <PromptEditorPageClient promptId={promptId} />;
}
