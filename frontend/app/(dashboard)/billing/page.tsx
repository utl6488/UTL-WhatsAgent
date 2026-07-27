import type { Metadata } from "next";
import { BillingPageClient } from "@/features/billing/components/BillingPageClient";

export const metadata: Metadata = {
  title: "Billing",
};

export default function BillingPage() {
  return <BillingPageClient />;
}
