"use client";

import { PieChart, Pie, Cell, ResponsiveContainer } from "recharts";
import { cn } from "@/lib/utils";

interface GaugeProps {
  value: number; // 0-100
  label: string;
  color?: string;
  className?: string;
}

export function Gauge({
  value,
  label,
  color = "hsl(var(--chart-1, 220 70% 50%))",
  className,
}: GaugeProps) {
  const clampedValue = Math.max(0, Math.min(100, value));
  const data = [
    { name: "value", value: clampedValue },
    { name: "remainder", value: 100 - clampedValue },
  ];

  return (
    <div className={cn("relative h-[200px] w-full", className)}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={data}
            startAngle={225}
            endAngle={-45}
            innerRadius="70%"
            outerRadius="90%"
            dataKey="value"
            stroke="none"
          >
            <Cell fill={color} />
            <Cell fill="hsl(var(--muted))" />
          </Pie>
        </PieChart>
      </ResponsiveContainer>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-3xl font-bold tabular-nums">
          {clampedValue}%
        </span>
        <span className="text-xs text-muted-foreground">{label}</span>
      </div>
    </div>
  );
}
