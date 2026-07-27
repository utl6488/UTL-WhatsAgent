"use client";

import { useCallback } from "react";

interface ExportOptions {
  data: Record<string, unknown>[];
  filename: string;
  columns: Record<string, string>; // key → header label mapping
}

export function useExportChart() {
  const exportCsv = useCallback(
    ({ data, filename, columns }: ExportOptions) => {
      if (!data.length) return;

      const keys = Object.keys(columns);
      const headers = Object.values(columns);

      const csvRows = [
        headers.join(","),
        ...data.map((row) =>
          keys
            .map((key) => {
              const value = row[key];
              const cell =
                value === null || value === undefined ? "" : String(value);
              // Escape commas and quotes
              if (cell.includes(",") || cell.includes('"') || cell.includes("\n")) {
                return `"${cell.replace(/"/g, '""')}"`;
              }
              return cell;
            })
            .join(",")
        ),
      ];

      const csvString = csvRows.join("\n");
      const blob = new Blob([csvString], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);

      const link = document.createElement("a");
      link.href = url;
      link.download = `${filename}.csv`;
      link.style.display = "none";
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    },
    []
  );

  return { exportCsv };
}
