"use client";

import { useState } from "react";
import { format } from "date-fns";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import {
  useWhatsappAccounts,
  type WhatsAppAccount,
} from "../hooks/useWhatsappAccounts";
import { useDeleteWhatsappAccount } from "../hooks/useDeleteWhatsappAccount";
import {
  MoreHorizontal,
  Pencil,
  Trash2,
  Unplug,
  Smartphone,
} from "lucide-react";

interface AccountsTableProps {
  onConnect: () => void;
  onEdit?: (account: WhatsAppAccount) => void;
}

function ChannelTypeBadge({
  type,
}: {
  type: WhatsAppAccount["channel_type"];
}) {
  return (
    <Badge variant={type === "cloud_api" ? "default" : "secondary"}>
      {type === "cloud_api" ? "Cloud API" : "QR Web"}
    </Badge>
  );
}

function StatusBadge({ status }: { status: WhatsAppAccount["status"] }) {
  const variants: Record<
    WhatsAppAccount["status"],
    "default" | "secondary" | "destructive" | "outline"
  > = {
    connected: "default",
    pairing: "secondary",
    disconnected: "outline",
    banned: "destructive",
  };

  return <Badge variant={variants[status]}>{status}</Badge>;
}

export function AccountsTable({ onConnect, onEdit }: AccountsTableProps) {
  const { data, isLoading, error, refetch } = useWhatsappAccounts();
  const deleteMutation = useDeleteWhatsappAccount();
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const handleDelete = (id: string) => {
    deleteMutation.mutate(id, {
      onSuccess: () => setConfirmDeleteId(null),
    });
  };

  if (error) {
    return (
      <ErrorState
        message="Failed to load WhatsApp accounts"
        onRetry={() => refetch()}
      />
    );
  }

  // Sort by paired_at descending
  const sorted = data?.data
    ? [...data.data].sort((a, b) => {
        const aTime = a.paired_at ? new Date(a.paired_at).getTime() : 0;
        const bTime = b.paired_at ? new Date(b.paired_at).getTime() : 0;
        return bTime - aTime;
      })
    : [];

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Display Name</TableHead>
          <TableHead>Phone</TableHead>
          <TableHead>Channel</TableHead>
          <TableHead>Status</TableHead>
          <TableHead>Paired At</TableHead>
          <TableHead className="w-[60px]">
            <span className="sr-only">Actions</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {isLoading ? (
          Array.from({ length: 3 }).map((_, i) => (
            <TableRow key={i}>
              <TableCell>
                <Skeleton className="h-4 w-24" />
              </TableCell>
              <TableCell>
                <Skeleton className="h-4 w-28" />
              </TableCell>
              <TableCell>
                <Skeleton className="h-4 w-16" />
              </TableCell>
              <TableCell>
                <Skeleton className="h-4 w-16" />
              </TableCell>
              <TableCell>
                <Skeleton className="h-4 w-20" />
              </TableCell>
              <TableCell>
                <Skeleton className="h-4 w-8" />
              </TableCell>
            </TableRow>
          ))
        ) : sorted.length === 0 ? (
          <TableRow>
            <TableCell colSpan={6}>
              <EmptyState
                icon={<Smartphone className="size-5" />}
                title="No WhatsApp accounts"
                description="Connect a WhatsApp number to start sending and receiving messages."
                action={{ label: "Connect a number", onClick: onConnect }}
              />
            </TableCell>
          </TableRow>
        ) : (
          sorted.map((account) => (
            <TableRow key={account.id}>
              <TableCell className="font-medium">
                {account.display_name}
              </TableCell>
              <TableCell>{account.phone ?? "—"}</TableCell>
              <TableCell>
                <ChannelTypeBadge type={account.channel_type} />
              </TableCell>
              <TableCell>
                <StatusBadge status={account.status} />
              </TableCell>
              <TableCell>
                {account.paired_at
                  ? format(new Date(account.paired_at), "MMM d, yyyy HH:mm")
                  : "—"}
              </TableCell>
              <TableCell>
                <DropdownMenu>
                  <DropdownMenuTrigger
                    render={<Button variant="ghost" size="icon-sm" />}
                  >
                    <MoreHorizontal className="size-4" />
                    <span className="sr-only">Open menu</span>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    {onEdit && (
                      <DropdownMenuItem onClick={() => onEdit(account)}>
                        <Pencil className="size-4" />
                        Edit
                      </DropdownMenuItem>
                    )}
                    {account.channel_type === "qr_web" &&
                      account.status === "connected" && (
                        <DropdownMenuItem
                          onClick={() => onEdit?.(account)}
                        >
                          <Unplug className="size-4" />
                          Disconnect
                        </DropdownMenuItem>
                      )}
                    <DropdownMenuSeparator />
                    {confirmDeleteId === account.id ? (
                      <DropdownMenuItem
                        variant="destructive"
                        onClick={() => handleDelete(account.id)}
                      >
                        <Trash2 className="size-4" />
                        Confirm Delete
                      </DropdownMenuItem>
                    ) : (
                      <DropdownMenuItem
                        variant="destructive"
                        onClick={() => setConfirmDeleteId(account.id)}
                      >
                        <Trash2 className="size-4" />
                        Delete
                      </DropdownMenuItem>
                    )}
                  </DropdownMenuContent>
                </DropdownMenu>
              </TableCell>
            </TableRow>
          ))
        )}
      </TableBody>
    </Table>
  );
}
