"use client";

import { useState } from "react";
import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";

interface QrRiskWarningProps {
  onAccept: (ackTimestamp: string) => void;
  onCancel: () => void;
}

export function QrRiskWarning({ onAccept, onCancel }: QrRiskWarningProps) {
  const [accepted, setAccepted] = useState(false);

  const handleContinue = () => {
    const ackTimestamp = new Date().toISOString();
    onAccept(ackTimestamp);
  };

  return (
    <div className="space-y-4">
      <div className="flex items-start gap-3 rounded-lg border border-destructive/30 bg-destructive/5 p-4">
        <AlertTriangle className="mt-0.5 size-5 shrink-0 text-destructive" />
        <div className="space-y-2 text-sm">
          <p className="font-semibold text-destructive">
            Important: Risk of Account Ban
          </p>
          <p className="text-foreground/80">
            Connecting via QR code uses WhatsApp&apos;s Web protocol, which is
            not officially supported by Meta for automated messaging. Your number{" "}
            <strong>can be banned without notice or appeal</strong>.
          </p>
          <p className="text-foreground/80">
            Do not use for OTPs, business-critical delivery, or numbers you
            can&apos;t afford to lose. For guaranteed delivery and Meta&apos;s
            business support, use the Cloud API channel.
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <Checkbox
          id="risk-ack"
          checked={accepted}
          onCheckedChange={(checked) => setAccepted(checked === true)}
        />
        <Label htmlFor="risk-ack" className="text-sm">
          I understand and accept this risk
        </Label>
      </div>

      <div className="flex justify-end gap-2 pt-2">
        <Button type="button" variant="outline" onClick={onCancel}>
          Back
        </Button>
        <Button
          type="button"
          disabled={!accepted}
          onClick={handleContinue}
        >
          Continue
        </Button>
      </div>
    </div>
  );
}
