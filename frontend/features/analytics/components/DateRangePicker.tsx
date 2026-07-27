"use client";

import { useCallback } from "react";
import { useSearchParams, usePathname, useRouter } from "next/navigation";
import { format, subDays } from "date-fns";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Calendar } from "lucide-react";

const PRESETS = [
  { label: "7 days", days: 7 },
  { label: "30 days", days: 30 },
  { label: "90 days", days: 90 },
] as const;

interface DateRangePickerProps {
  className?: string;
}

export function DateRangePicker({ className }: DateRangePickerProps) {
  const searchParams = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();

  const from = searchParams.get("from") ?? format(subDays(new Date(), 30), "yyyy-MM-dd");
  const to = searchParams.get("to") ?? format(new Date(), "yyyy-MM-dd");

  const updateRange = useCallback(
    (newFrom: string, newTo: string) => {
      const params = new URLSearchParams(searchParams.toString());
      params.set("from", newFrom);
      params.set("to", newTo);
      router.push(`${pathname}?${params.toString()}`);
    },
    [searchParams, pathname, router]
  );

  const handlePreset = useCallback(
    (days: number) => {
      const newTo = format(new Date(), "yyyy-MM-dd");
      const newFrom = format(subDays(new Date(), days), "yyyy-MM-dd");
      updateRange(newFrom, newTo);
    },
    [updateRange]
  );

  return (
    <div className={cn("flex flex-wrap items-center gap-2", className)}>
      <Calendar className="size-4 text-muted-foreground" />
      <div className="flex items-center gap-1.5">
        <Input
          type="date"
          value={from}
          onChange={(e) => updateRange(e.target.value, to)}
          className="h-8 w-[140px] text-xs"
          aria-label="Start date"
        />
        <span className="text-xs text-muted-foreground">to</span>
        <Input
          type="date"
          value={to}
          onChange={(e) => updateRange(from, e.target.value)}
          className="h-8 w-[140px] text-xs"
          aria-label="End date"
        />
      </div>
      <div className="flex items-center gap-1">
        {PRESETS.map(({ label, days }) => (
          <Button
            key={days}
            variant="ghost"
            size="sm"
            className="h-7 text-xs"
            onClick={() => handlePreset(days)}
          >
            {label}
          </Button>
        ))}
      </div>
    </div>
  );
}
