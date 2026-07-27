import type { Metadata } from "next";
import { ConversationDetailPageClient } from "@/features/conversations/components/ConversationDetailPageClient";

export const metadata: Metadata = {
  title: "Conversation",
};

export default async function ConversationDetailPage({
  params,
}: {
  params: Promise<{ conversationId: string }>;
}) {
  const { conversationId } = await params;
  return <ConversationDetailPageClient conversationId={conversationId} />;
}
