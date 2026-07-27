import type { Metadata } from "next";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/feedback/EmptyState";
import { Building2 } from "lucide-react";

export const metadata: Metadata = {
  title: "Tenants",
};

export default function TenantsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Tenants"
        description="Manage platform tenants and their configurations"
      />
      <EmptyState
        icon={<Building2 className="size-5" />}
        title="No tenants to display"
        description="Tenant management will be available once the backend API is connected."
      />
    </div>
  );
}
