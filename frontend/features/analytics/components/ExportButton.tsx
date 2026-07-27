"use client";

import { Button } from "@/components/ui/button";
import { Download } from "lucide-react";
import { useExportChart } from "../hooks/useExportChart";

interface ExportButtonProps {
  data: Record<string, unknown>[];
  filename: string;
  columns: Record<string, string>;
}

export function ExportButton({ data, filename, columns }: ExportButtonProps) {
  const { exportCsv } = useExportChart();

  return (
    <Button
      variant="ghost"
      size="sm"
      className="h-7 text-xs"
      onClick={() => exportCsv({ data, filename, columns })}
      disabled={!data.length}
      aria-label={`Export ${filename} as CSV`}
    >
      <Download className="mr-1 size-3" />
      Export
    </Button>
  );
}
