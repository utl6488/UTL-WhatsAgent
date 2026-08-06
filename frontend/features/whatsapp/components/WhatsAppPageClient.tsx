"use client";

import { useState, Suspense } from "react";
import { Plus } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Can } from "@/components/auth/Can";
import { AccountsTable } from "./AccountsTable";
import { ConnectAccountDialog } from "./ConnectAccountDialog";

export function WhatsAppPageClient() {
  const [connectOpen, setConnectOpen] = useState(false);

  return (
    <Can
      action="whatsapp:manage"
      fallback={
        <div className="py-12 text-center text-sm text-muted-foreground">
          You do not have permission to manage WhatsApp accounts.
        </div>
      }
    >
      <div className="space-y-6">
        <PageHeader
          title="WhatsApp Accounts"
          description="Manage connected WhatsApp numbers for messaging."
          actions={
            <Button onClick={() => setConnectOpen(true)}>
              <Plus className="size-4" />
              Connect a number
            </Button>
          }
        />

        <Suspense
          fallback={
            <div className="py-8 text-center text-sm text-muted-foreground">
              Loading...
            </div>
          }
        >
          <AccountsTable
            onConnect={() => setConnectOpen(true)}
          />
        </Suspense>

        <ConnectAccountDialog
          open={connectOpen}
          onOpenChange={setConnectOpen}
        />
      </div>
    </Can>
  );
}
