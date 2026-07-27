"use client";

import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { useBillingSummary } from "../hooks/useBillingSummary";
import { cn } from "@/lib/utils";
import { Check, X } from "lucide-react";

const PLANS = [
  {
    id: "free",
    name: "Free",
    price: 0,
    interval: "monthly" as const,
    features: [
      { name: "100 conversations/mo", included: true },
      { name: "1 AI model", included: true },
      { name: "Basic analytics", included: true },
      { name: "Knowledge base", included: false },
      { name: "Custom prompts", included: false },
      { name: "Priority support", included: false },
      { name: "SSO", included: false },
    ],
  },
  {
    id: "pro",
    name: "Pro",
    price: 49,
    interval: "monthly" as const,
    features: [
      { name: "Unlimited conversations", included: true },
      { name: "All AI models", included: true },
      { name: "Advanced analytics", included: true },
      { name: "Knowledge base", included: true },
      { name: "Custom prompts", included: true },
      { name: "Priority support", included: false },
      { name: "SSO", included: false },
    ],
  },
  {
    id: "enterprise",
    name: "Enterprise",
    price: 199,
    interval: "monthly" as const,
    features: [
      { name: "Unlimited conversations", included: true },
      { name: "All AI models", included: true },
      { name: "Advanced analytics", included: true },
      { name: "Knowledge base", included: true },
      { name: "Custom prompts", included: true },
      { name: "Priority support", included: true },
      { name: "SSO", included: true },
    ],
  },
];

interface PlanComparisonProps {
  onSelectPlan: (planId: string) => void;
}

export function PlanComparison({ onSelectPlan }: PlanComparisonProps) {
  const { data } = useBillingSummary();
  const currentPlanId = data?.data?.currentPlan.id;

  return (
    <div className="grid gap-4 md:grid-cols-3">
      {PLANS.map((plan) => {
        const isCurrent = plan.id === currentPlanId;

        return (
          <Card
            key={plan.id}
            className={cn(isCurrent && "ring-2 ring-primary")}
          >
            <CardHeader>
              <CardTitle className="flex items-center justify-between">
                <span>{plan.name}</span>
                {isCurrent && (
                  <span className="text-xs font-normal text-primary">
                    Current
                  </span>
                )}
              </CardTitle>
              <p className="text-2xl font-bold">
                ${plan.price}
                <span className="text-sm font-normal text-muted-foreground">
                  /mo
                </span>
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              <ul className="space-y-2">
                {plan.features.map((feature) => (
                  <li
                    key={feature.name}
                    className="flex items-center gap-2 text-sm"
                  >
                    {feature.included ? (
                      <Check className="size-3.5 text-green-600" />
                    ) : (
                      <X className="size-3.5 text-muted-foreground" />
                    )}
                    <span
                      className={cn(
                        !feature.included && "text-muted-foreground"
                      )}
                    >
                      {feature.name}
                    </span>
                  </li>
                ))}
              </ul>

              <Button
                className="w-full"
                variant={isCurrent ? "outline" : "default"}
                disabled={isCurrent}
                onClick={() => onSelectPlan(plan.id)}
              >
                {isCurrent ? "Current Plan" : "Select Plan"}
              </Button>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
