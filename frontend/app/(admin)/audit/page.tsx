import type { Metadata } from "next";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ScrollText } from "lucide-react";

export const metadata: Metadata = {
  title: "Audit Log",
};

export default function AuditPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Audit Log"
        description="Cross-tenant audit trail for platform-level events"
      />
      <EmptyState
        icon={<ScrollText className="size-5" />}
        title="No audit entries"
        description="Audit log will be available once the backend API is connected."
      />
    </div>
  );
}
