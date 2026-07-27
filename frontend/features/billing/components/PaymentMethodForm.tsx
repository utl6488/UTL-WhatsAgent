"use client";

import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { CreditCard } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * Placeholder for Stripe Elements integration.
 * In production, this would load Stripe.js and mount a CardElement iframe.
 * No PCI data is handled in our DOM — only the Stripe iframe would collect card info.
 */
export function PaymentMethodForm() {
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <CreditCard className="size-4 text-muted-foreground" />
          <CardTitle>Payment Method</CardTitle>
        </div>
        <CardDescription>
          Securely managed by Stripe. Your card details never touch our
          servers.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {/* Stripe Elements iframe placeholder */}
        <div
          className={cn(
            "flex h-[120px] w-full items-center justify-center",
            "rounded-lg border-2 border-dashed border-muted-foreground/25",
            "bg-muted/30 text-sm text-muted-foreground"
          )}
          aria-label="Stripe payment form placeholder"
          role="region"
        >
          <div className="flex flex-col items-center gap-2">
            <CreditCard className="size-6" />
            <span>Stripe Elements will render here</span>
            <span className="text-xs">
              (Secure iframe — no PCI data in our DOM)
            </span>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
