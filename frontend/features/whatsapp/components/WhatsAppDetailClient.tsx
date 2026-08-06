"use client";

import { useState, useCallback } from "react";
import { format } from "date-fns";
import { ArrowLeft, RefreshCw, Unplug } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Can } from "@/components/auth/Can";
import { endpoints } from "@/lib/api/endpoints";
import { useWhatsappAccount } from "../hooks/useWhatsappAccount";
import { useDisconnectWhatsappAccount } from "../hooks/useDisconnectWhatsappAccount";
import { QrScanPanel } from "./QrScanPanel";
import { useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";

interface WhatsAppDetailClientProps {
  accountId: string;
}

export function WhatsAppDetailClient({ accountId }: WhatsAppDetailClientProps) {
  const queryClient = useQueryClient();
  const { data: account, isLoading, error, refetch } = useWhatsappAccount(accountId);
  const disconnectMutation = useDisconnectWhatsappAccount();
  const [reconnectOpen, setReconnectOpen] = useState(false);
  const [streamUrl, setStreamUrl] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);

  const handleDisconnect = () => {
    disconnectMutation.mutate(accountId, {
      onSuccess: () => {
        refetch();
      },
    });
  };

  const handleReconnect = async () => {
    setReconnectOpen(true);
    try {
      const res = (await endpoints.whatsapp.createQrSession(accountId, {})) as {
        session_id: string;
        stream_url: string;
      };
      setSessionId(res.session_id);
      setStreamUrl(res.stream_url);
    } catch {
      toast.error("Failed to start QR session");
      setReconnectOpen(false);
    }
  };

  const handlePaired: (displayPhone: string, displayName: string) => void = useCallback(() => {
    queryClient.invalidateQueries({ queryKey: qk.whatsapp.all });
    toast.success("WhatsApp number reconnected");
    setTimeout(() => {
      setReconnectOpen(false);
      setStreamUrl(null);
      setSessionId(null);
      refetch();
    }, 2000);
  }, [queryClient, refetch]);

  const handleCancelReconnect = () => {
    if (sessionId) {
      endpoints.whatsapp.deleteQrSession(accountId, sessionId).catch(() => {});
    }
    setReconnectOpen(false);
    setStreamUrl(null);
    setSessionId(null);
  };

  const handleRetry = async () => {
    setStreamUrl(null);
    setSessionId(null);
    try {
      const res = (await endpoints.whatsapp.createQrSession(accountId, {})) as {
        session_id: string;
        stream_url: string;
      };
      setSessionId(res.session_id);
      setStreamUrl(res.stream_url);
    } catch {
      toast.error("Failed to restart QR session");
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-48" />
        <div className="space-y-3">
          <Skeleton className="h-4 w-64" />
          <Skeleton className="h-4 w-40" />
          <Skeleton className="h-4 w-32" />
        </div>
      </div>
    );
  }

  if (error || !account) {
    return (
      <ErrorState
        message="Failed to load account details"
        onRetry={() => refetch()}
      />
    );
  }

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
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="icon-sm" render={<Link href="/settings/whatsapp" />}>
              <ArrowLeft className="size-4" />
              <span className="sr-only">Back to accounts</span>
          </Button>
          <PageHeader
            title={account.display_name}
            description={account.phone ?? "Phone not yet assigned"}
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div className="rounded-lg border p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Channel Type</p>
            <Badge
              variant={
                account.channel_type === "cloud_api" ? "default" : "secondary"
              }
            >
              {account.channel_type === "cloud_api" ? "Cloud API" : "QR Web"}
            </Badge>
          </div>
          <div className="rounded-lg border p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Status</p>
            <Badge
              variant={
                account.status === "connected"
                  ? "default"
                  : account.status === "banned"
                    ? "destructive"
                    : "outline"
              }
            >
              {account.status}
            </Badge>
          </div>
          <div className="rounded-lg border p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Paired At</p>
            <p className="text-sm font-medium">
              {account.paired_at
                ? format(new Date(account.paired_at), "PPpp")
                : "—"}
            </p>
          </div>
        </div>

        {/* QR account actions */}
        {account.channel_type === "qr_web" && (
          <div className="flex items-center gap-2">
            {(account.status === "disconnected" ||
              account.status === "banned") && (
              <Button variant="outline" onClick={handleReconnect}>
                <RefreshCw className="size-4" />
                Reconnect
              </Button>
            )}

            {account.status === "connected" && (
              <AlertDialog>
                <AlertDialogTrigger
                  render={
                    <Button variant="outline">
                      <Unplug className="size-4" />
                      Disconnect
                    </Button>
                  }
                />
                <AlertDialogContent>
                  <AlertDialogHeader>
                    <AlertDialogTitle>Disconnect WhatsApp?</AlertDialogTitle>
                    <AlertDialogDescription>
                      This will wipe the authentication store for this number. You
                      will need to re-scan the QR code to reconnect.
                    </AlertDialogDescription>
                  </AlertDialogHeader>
                  <AlertDialogFooter>
                    <AlertDialogCancel>Cancel</AlertDialogCancel>
                    <AlertDialogAction onClick={handleDisconnect}>
                      Disconnect
                    </AlertDialogAction>
                  </AlertDialogFooter>
                </AlertDialogContent>
              </AlertDialog>
            )}
          </div>
        )}
      </div>

      {/* Reconnect QR dialog */}
      <Dialog open={reconnectOpen} onOpenChange={(open) => {
        if (!open) handleCancelReconnect();
      }}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Reconnect — Scan QR Code</DialogTitle>
          </DialogHeader>
          <QrScanPanel
            streamUrl={streamUrl}
            onPaired={handlePaired}
            onCancel={handleCancelReconnect}
            onRetry={handleRetry}
          />
        </DialogContent>
      </Dialog>
    </Can>
  );
}
