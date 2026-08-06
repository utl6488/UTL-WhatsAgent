"use client";

import { useState, useCallback } from "react";
import { Cloud, QrCode } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { CloudApiForm } from "./CloudApiForm";
import { QrRiskWarning } from "./QrRiskWarning";
import { QrScanPanel } from "./QrScanPanel";

type Step =
  | "picker"
  | "cloud_api"
  | "qr_name"
  | "qr_risk"
  | "qr_scan";

interface ConnectAccountDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function ConnectAccountDialog({
  open,
  onOpenChange,
}: ConnectAccountDialogProps) {
  const queryClient = useQueryClient();
  const [step, setStep] = useState<Step>("picker");
  const [displayName, setDisplayName] = useState("");
  const [riskAckAt, setRiskAckAt] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [accountId, setAccountId] = useState<string | null>(null);
  const [streamUrl, setStreamUrl] = useState<string | null>(null);

  const reset = useCallback(() => {
    setStep("picker");
    setDisplayName("");
    setRiskAckAt(null);
    setSessionId(null);
    setAccountId(null);
    setStreamUrl(null);
  }, []);

  const handleClose = (nextOpen: boolean) => {
    if (!nextOpen) {
      // Cancel active session if one exists
      if (accountId && sessionId) {
        endpoints.whatsapp
          .deleteQrSession(accountId, sessionId)
          .catch(() => {});
      }
      reset();
    }
    onOpenChange(nextOpen);
  };

  const handleCloudApiSuccess = () => {
    reset();
    onOpenChange(false);
  };

  const handleRiskAccept = (ackTimestamp: string) => {
    setRiskAckAt(ackTimestamp);
    setStep("qr_scan");
    startQrSession(ackTimestamp);
  };

  const startQrSession = async (ackTs?: string) => {
    try {
      // Create the account first (qr_web type)
      const accountRes = (await endpoints.whatsapp.createAccount({
        display_name: displayName,
        display_phone: "pending",
        channel_type: "qr_web",
        risk_ack_at: ackTs || riskAckAt,
      })) as { id: string };

      setAccountId(accountRes.id);

      // Start QR session
      const sessionRes = (await endpoints.whatsapp.createQrSession(
        accountRes.id,
        { risk_ack_at: ackTs || riskAckAt }
      )) as { sessionId: string; streamUrl: string };

      setSessionId(sessionRes.sessionId);
      setStreamUrl(sessionRes.streamUrl);
    } catch {
      toast.error("Failed to start QR session");
      setStep("qr_risk");
    }
  };

  const handlePaired: (displayPhone: string, displayName: string) => void = useCallback(
    () => {
      queryClient.invalidateQueries({ queryKey: qk.whatsapp.all });
      toast.success("WhatsApp number connected");
      // Close after 2s
      setTimeout(() => {
        reset();
        onOpenChange(false);
      }, 2000);
    },
    [queryClient, onOpenChange, reset]
  );

  const handleRetry = () => {
    setStreamUrl(null);
    setSessionId(null);
    if (accountId) {
      // Start a new session on the existing account
      endpoints.whatsapp
        .createQrSession(accountId, { risk_ack_at: riskAckAt })
        .then((res) => {
          const { sessionId: newSessionId, streamUrl: newStreamUrl } = res as {
            sessionId: string;
            streamUrl: string;
          };
          setSessionId(newSessionId);
          setStreamUrl(newStreamUrl);
        })
        .catch(() => {
          toast.error("Failed to restart QR session");
        });
    }
  };

  const handleCancel = () => {
    if (accountId && sessionId) {
      endpoints.whatsapp
        .deleteQrSession(accountId, sessionId)
        .catch(() => {});
    }
    reset();
    onOpenChange(false);
  };

  const stepTitle: Record<Step, string> = {
    picker: "Connect a WhatsApp Number",
    cloud_api: "Connect via Cloud API",
    qr_name: "Name Your Account",
    qr_risk: "Risk Acknowledgement",
    qr_scan: "Scan QR Code",
  };

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{stepTitle[step]}</DialogTitle>
          {step === "picker" && (
            <DialogDescription>
              Choose how you want to connect your WhatsApp number.
            </DialogDescription>
          )}
        </DialogHeader>

        {step === "picker" && (
          <div className="grid grid-cols-2 gap-3 py-4">
            <button
              type="button"
              className="flex flex-col items-center gap-3 rounded-lg border p-6 text-center transition-colors hover:border-primary hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              onClick={() => setStep("cloud_api")}
            >
              <Cloud className="size-8 text-primary" />
              <div>
                <p className="text-sm font-medium">Meta Cloud API</p>
                <p className="text-xs text-muted-foreground">
                  Official, requires access token
                </p>
              </div>
            </button>
            <button
              type="button"
              className="flex flex-col items-center gap-3 rounded-lg border p-6 text-center transition-colors hover:border-primary hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              onClick={() => setStep("qr_name")}
            >
              <QrCode className="size-8 text-primary" />
              <div>
                <p className="text-sm font-medium">Scan QR Code</p>
                <p className="text-xs text-muted-foreground">
                  WhatsApp Web protocol
                </p>
              </div>
            </button>
          </div>
        )}

        {step === "cloud_api" && (
          <CloudApiForm
            onSuccess={handleCloudApiSuccess}
            onCancel={() => setStep("picker")}
          />
        )}

        {step === "qr_name" && (
          <div className="space-y-4 py-2">
            <div className="space-y-2">
              <Label htmlFor="qr-display-name">Display Name</Label>
              <Input
                id="qr-display-name"
                placeholder="e.g. My Personal WhatsApp"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                This name helps you identify this account. The phone number will
                be filled in automatically after pairing.
              </p>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setStep("picker")}>
                Back
              </Button>
              <Button
                disabled={!displayName.trim()}
                onClick={() => setStep("qr_risk")}
              >
                Next
              </Button>
            </div>
          </div>
        )}

        {step === "qr_risk" && (
          <QrRiskWarning
            onAccept={handleRiskAccept}
            onCancel={() => setStep("qr_name")}
          />
        )}

        {step === "qr_scan" && (
          <QrScanPanel
            streamUrl={streamUrl}
            onPaired={handlePaired}
            onCancel={handleCancel}
            onRetry={handleRetry}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
