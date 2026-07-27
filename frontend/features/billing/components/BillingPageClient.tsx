"use client";

import { useState } from "react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { PlanCard } from "./PlanCard";
import { PlanComparison } from "./PlanComparison";
import { InvoiceTable } from "./InvoiceTable";
import { PaymentMethodForm } from "./PaymentMethodForm";
import { UpgradeDialog } from "./UpgradeDialog";
import { CancelSubscriptionDialog } from "./CancelSubscriptionDialog";

const PLAN_DETAILS: Record<
  string,
  { name: string; price: number; features: string[] }
> = {
  free: {
    name: "Free",
    price: 0,
    features: ["100 conversations/mo", "1 AI model", "Basic analytics"],
  },
  pro: {
    name: "Pro",
    price: 49,
    features: [
      "Unlimited conversations",
      "All AI models",
      "Advanced analytics",
      "Knowledge base",
      "Custom prompts",
    ],
  },
  enterprise: {
    name: "Enterprise",
    price: 199,
    features: [
      "Unlimited conversations",
      "All AI models",
      "Advanced analytics",
      "Knowledge base",
      "Custom prompts",
      "Priority support",
      "SSO",
    ],
  },
};

export function BillingPageClient() {
  const [showComparison, setShowComparison] = useState(false);
  const [upgradeTarget, setUpgradeTarget] = useState<string | null>(null);
  const [showCancel, setShowCancel] = useState(false);

  const handleSelectPlan = (planId: string) => {
    setUpgradeTarget(planId);
  };

  const targetPlan = upgradeTarget ? PLAN_DETAILS[upgradeTarget] : null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Billing"
        description="Manage your subscription, payment method, and invoices"
        actions={
          <Button
            variant="ghost"
            size="sm"
            className="text-destructive"
            onClick={() => setShowCancel(true)}
          >
            Cancel Subscription
          </Button>
        }
      />

      {/* Current plan */}
      <PlanCard onChangePlan={() => setShowComparison(!showComparison)} />

      {/* Plan comparison */}
      {showComparison && (
        <PlanComparison onSelectPlan={handleSelectPlan} />
      )}

      {/* Payment method */}
      <PaymentMethodForm />

      {/* Invoices */}
      <InvoiceTable />

      {/* Upgrade dialog */}
      {targetPlan && (
        <UpgradeDialog
          open={!!upgradeTarget}
          onOpenChange={(open) => {
            if (!open) setUpgradeTarget(null);
          }}
          targetPlanId={upgradeTarget!}
          targetPlanName={targetPlan.name}
          targetPlanPrice={targetPlan.price}
          targetPlanFeatures={targetPlan.features}
        />
      )}

      {/* Cancel subscription dialog */}
      <CancelSubscriptionDialog
        open={showCancel}
        onOpenChange={setShowCancel}
      />
    </div>
  );
}
