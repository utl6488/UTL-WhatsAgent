"use client";

import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useCancelSubscription } from "../hooks/useCancelSubscription";
import { useBillingSummary } from "../hooks/useBillingSummary";
import { AlertTriangle, X } from "lucide-react";
import { cn } from "@/lib/utils";

interface CancelSubscriptionDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const FEATURES_LOST = [
  "AI-powered conversations",
  "Knowledge base access",
  "Custom prompts",
  "Advanced analytics",
  "Priority support",
];

export function CancelSubscriptionDialog({
  open,
  onOpenChange,
}: CancelSubscriptionDialogProps) {
  const cancelSubscription = useCancelSubscription();
  const { data } = useBillingSummary();
  const [confirmText, setConfirmText] = useState("");

  const isConfirmed = confirmText === "CANCEL";
  const planName = data?.data?.currentPlan.name ?? "your plan";

  const handleCancel = () => {
    cancelSubscription.mutate(undefined, {
      onSuccess: () => {
        onOpenChange(false);
        setConfirmText("");
      },
    });
  };

  const handleClose = () => {
    setConfirmText("");
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-destructive">
            <AlertTriangle className="size-5" />
            Cancel Subscription
          </DialogTitle>
          <DialogDescription>
            Are you sure you want to cancel your{" "}
            <span className="font-medium">{planName}</span> subscription?
            This action cannot be easily undone.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-4">
          {/* Loss of features warning */}
          <div
            className={cn(
              "rounded-lg border border-destructive/30 bg-destructive/5 p-4"
            )}
          >
            <p className="mb-2 text-sm font-medium text-destructive">
              You will lose access to:
            </p>
            <ul className="space-y-1.5">
              {FEATURES_LOST.map((feature) => (
                <li
                  key={feature}
                  className="flex items-center gap-2 text-sm text-muted-foreground"
                >
                  <X className="size-3.5 text-destructive" />
                  {feature}
                </li>
              ))}
            </ul>
          </div>

          {/* Typed confirmation */}
          <div>
            <label
              htmlFor="cancel-confirm"
              className="mb-1.5 block text-sm font-medium"
            >
              Type <span className="font-mono font-bold">CANCEL</span> to
              confirm
            </label>
            <Input
              id="cancel-confirm"
              value={confirmText}
              onChange={(e) => setConfirmText(e.target.value)}
              placeholder="CANCEL"
              autoComplete="off"
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={handleClose}>
            Keep Subscription
          </Button>
          <Button
            variant="destructive"
            onClick={handleCancel}
            disabled={!isConfirmed || cancelSubscription.isPending}
          >
            {cancelSubscription.isPending
              ? "Cancelling..."
              : "Cancel Subscription"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
