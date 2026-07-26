"use client";

import { useMemo } from "react";
import { cn } from "@/lib/utils";

interface PasswordStrengthMeterProps {
  password: string;
}

type Strength = "weak" | "fair" | "good" | "strong";

function calculateStrength(password: string): { level: number; label: Strength } {
  if (!password) return { level: 0, label: "weak" };

  let score = 0;
  if (password.length >= 8) score++;
  if (password.length >= 12) score++;
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score++;
  if (/\d/.test(password)) score++;
  if (/[^a-zA-Z0-9]/.test(password)) score++;

  if (score <= 1) return { level: 1, label: "weak" };
  if (score <= 2) return { level: 2, label: "fair" };
  if (score <= 3) return { level: 3, label: "good" };
  return { level: 4, label: "strong" };
}

const strengthColors: Record<Strength, string> = {
  weak: "bg-destructive",
  fair: "bg-warning",
  good: "bg-info",
  strong: "bg-success",
};

export function PasswordStrengthMeter({ password }: PasswordStrengthMeterProps) {
  const { level, label } = useMemo(() => calculateStrength(password), [password]);

  if (!password) return null;

  return (
    <div className="space-y-1">
      <div className="flex gap-1">
        {Array.from({ length: 4 }).map((_, i) => (
          <div
            key={i}
            className={cn(
              "h-1.5 flex-1 rounded-full transition-colors",
              i < level ? strengthColors[label] : "bg-muted"
            )}
          />
        ))}
      </div>
      <p
        className={cn(
          "text-xs capitalize",
          label === "weak" && "text-destructive",
          label === "fair" && "text-warning-foreground",
          label === "good" && "text-info-foreground",
          label === "strong" && "text-success-foreground"
        )}
      >
        {label}
      </p>
    </div>
  );
}
