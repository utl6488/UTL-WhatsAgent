import type { Metadata } from "next";
import { ConversationsPageClient } from "@/features/conversations/components/ConversationsPageClient";

export const metadata: Metadata = {
  title: "Conversations",
};

export default function ConversationsPage() {
  return <ConversationsPageClient />;
}
