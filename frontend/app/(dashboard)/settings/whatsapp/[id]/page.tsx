import type { Metadata } from "next";
import { WhatsAppDetailClient } from "@/features/whatsapp/components/WhatsAppDetailClient";

export const metadata: Metadata = {
  title: "WhatsApp Account Details",
};

export default async function WhatsAppDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <WhatsAppDetailClient accountId={id} />;
}
