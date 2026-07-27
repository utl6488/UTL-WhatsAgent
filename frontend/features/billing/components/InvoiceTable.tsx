"use client";

import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useInvoices, type Invoice } from "../hooks/useInvoices";
import { cn } from "@/lib/utils";
import { Download, FileText } from "lucide-react";
import { format } from "date-fns";

export function InvoiceTable() {
  const { data, isLoading } = useInvoices();

  const invoices: Invoice[] = data?.data ?? [];

  const statusStyles: Record<string, string> = {
    paid: "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200",
    pending:
      "bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200",
    failed: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
  };

  if (isLoading) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Invoices</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {Array.from({ length: 3 }).map((_, i) => (
              <Skeleton key={i} className="h-12 w-full" />
            ))}
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <FileText className="size-4 text-muted-foreground" />
          Invoices
        </CardTitle>
      </CardHeader>
      <CardContent>
        {invoices.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <FileText className="mb-2 size-8 text-muted-foreground" />
            <p className="text-sm text-muted-foreground">
              No invoices yet
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left">
                  <th className="pb-2 font-medium">Date</th>
                  <th className="pb-2 font-medium">Description</th>
                  <th className="pb-2 text-right font-medium">Amount</th>
                  <th className="pb-2 font-medium">Status</th>
                  <th className="pb-2 text-right font-medium">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {invoices.map((invoice) => (
                  <tr
                    key={invoice.id}
                    className="border-b last:border-0 hover:bg-muted/50"
                  >
                    <td className="py-2.5">
                      {format(new Date(invoice.date), "MMM d, yyyy")}
                    </td>
                    <td className="py-2.5">{invoice.description}</td>
                    <td className="py-2.5 text-right tabular-nums">
                      ${invoice.amount.toFixed(2)}
                    </td>
                    <td className="py-2.5">
                      <Badge
                        className={cn(
                          "text-xs capitalize",
                          statusStyles[invoice.status] ?? ""
                        )}
                      >
                        {invoice.status}
                      </Badge>
                    </td>
                    <td className="py-2.5 text-right">
                      {invoice.pdfUrl && (
                        <Button
                          variant="ghost"
                          size="sm"
                          render={
                            <a
                              href={invoice.pdfUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              aria-label={`Download invoice from ${invoice.date}`}
                            />
                          }
                        >
                          <Download className="size-3.5" />
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
