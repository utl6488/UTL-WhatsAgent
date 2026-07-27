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
import { useChangePlan } from "../hooks/useChangePlan";
import { useBillingSummary } from "../hooks/useBillingSummary";
import { Check, ArrowRight } from "lucide-react";

interface UpgradeDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  targetPlanId: string;
  targetPlanName: string;
  targetPlanPrice: number;
  targetPlanFeatures: string[];
}

export function UpgradeDialog({
  open,
  onOpenChange,
  targetPlanId,
  targetPlanName,
  targetPlanPrice,
  targetPlanFeatures,
}: UpgradeDialogProps) {
  const changePlan = useChangePlan();
  const { data } = useBillingSummary();
  const [confirmed, setConfirmed] = useState(false);

  const currentPlan = data?.data?.currentPlan;

  const handleConfirm = () => {
    if (!confirmed) {
      setConfirmed(true);
      return;
    }

    changePlan.mutate(targetPlanId, {
      onSuccess: () => {
        onOpenChange(false);
        setConfirmed(false);
      },
    });
  };

  const handleCancel = () => {
    setConfirmed(false);
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Confirm Plan Change</DialogTitle>
          <DialogDescription>
            You are changing from{" "}
            <span className="font-medium">{currentPlan?.name ?? "your current plan"}</span>
            {" "}to{" "}
            <span className="font-medium">{targetPlanName}</span>.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-4">
          {/* Price change */}
          <div className="flex items-center gap-3 text-sm">
            <span className="text-muted-foreground">
              ${currentPlan?.price ?? 0}/mo
            </span>
            <ArrowRight className="size-4 text-muted-foreground" />
            <span className="font-semibold">${targetPlanPrice}/mo</span>
          </div>

          {/* Features gained */}
          <div>
            <p className="mb-2 text-sm font-medium">Features included:</p>
            <ul className="space-y-1.5">
              {targetPlanFeatures.map((feature) => (
                <li
                  key={feature}
                  className="flex items-center gap-2 text-sm"
                >
                  <Check className="size-3.5 text-green-600" />
                  {feature}
                </li>
              ))}
            </ul>
          </div>

          {confirmed && (
            <p className="rounded-md bg-muted px-3 py-2 text-sm text-muted-foreground">
              Click &quot;Confirm upgrade&quot; again to finalize the change.
              Your billing will be prorated.
            </p>
          )}
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={handleCancel}>
            Cancel
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={changePlan.isPending}
          >
            {changePlan.isPending
              ? "Processing..."
              : confirmed
                ? "Confirm upgrade"
                : "Upgrade"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
