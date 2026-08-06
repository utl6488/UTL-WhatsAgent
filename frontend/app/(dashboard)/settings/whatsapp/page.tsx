import type { Metadata } from "next";
import { WhatsAppPageClient } from "@/features/whatsapp/components/WhatsAppPageClient";

export const metadata: Metadata = {
  title: "WhatsApp Accounts",
};

export default function WhatsAppAccountsPage() {
  return <WhatsAppPageClient />;
}
