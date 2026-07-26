"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  Eye,
  RefreshCw,
  Trash2,
  FileText,
  MoreHorizontal,
} from "lucide-react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/feedback/EmptyState";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { IndexStatusBadge } from "./IndexStatusBadge";
import { DeleteDocumentDialog } from "./DeleteDocumentDialog";
import { useKbDocuments } from "../hooks/useKbDocuments";
import { useReindexDocument } from "../hooks/useReindexDocument";
import type { KbDocument } from "../types";

interface KbDocumentTableProps {
  onUploadClick: () => void;
}

export function KbDocumentTable({ onUploadClick }: KbDocumentTableProps) {
  const { data, isLoading } = useKbDocuments();
  const router = useRouter();
  const [deleteDoc, setDeleteDoc] = useState<KbDocument | null>(null);

  if (isLoading) {
    return <TableSkeleton />;
  }

  if (!data?.data || data.data.length === 0) {
    return (
      <EmptyState
        icon={<FileText className="size-5" />}
        title="No documents yet"
        description="Upload documents to build your knowledge base."
        action={{ label: "Upload Documents", onClick: onUploadClick }}
      />
    );
  }

  return (
    <>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Name</TableHead>
            <TableHead>Type</TableHead>
            <TableHead>Size</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Uploaded</TableHead>
            <TableHead className="w-12">
              <span className="sr-only">Actions</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.data.map((doc) => (
            <DocumentRow
              key={doc.id}
              document={doc}
              onView={() => router.push(`/knowledge-base/${doc.id}`)}
              onDelete={() => setDeleteDoc(doc)}
            />
          ))}
        </TableBody>
      </Table>

      <DeleteDocumentDialog
        document={deleteDoc}
        onClose={() => setDeleteDoc(null)}
      />
    </>
  );
}

function DocumentRow({
  document,
  onView,
  onDelete,
}: {
  document: KbDocument;
  onView: () => void;
  onDelete: () => void;
}) {
  const { mutate: reindex, isPending: isReindexing } = useReindexDocument(
    document.id
  );

  return (
    <TableRow>
      <TableCell className="font-medium">{document.name}</TableCell>
      <TableCell className="uppercase text-muted-foreground">
        {document.fileType}
      </TableCell>
      <TableCell className="text-muted-foreground">
        {formatFileSize(document.size)}
      </TableCell>
      <TableCell>
        <IndexStatusBadge status={document.status} />
      </TableCell>
      <TableCell className="text-muted-foreground">
        {new Date(document.uploadedAt).toLocaleDateString()}
      </TableCell>
      <TableCell>
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button variant="ghost" size="icon-sm" aria-label="Row actions" />
            }
          >
            <MoreHorizontal className="size-4" />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={onView}>
              <Eye className="size-4" />
              View Details
            </DropdownMenuItem>
            <DropdownMenuItem
              onClick={() => reindex()}
              disabled={isReindexing || document.status === "indexing"}
            >
              <RefreshCw className="size-4" />
              Reindex
            </DropdownMenuItem>
            <DropdownMenuItem
              onClick={onDelete}
              className="text-destructive focus:text-destructive"
            >
              <Trash2 className="size-4" />
              Delete
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </TableCell>
    </TableRow>
  );
}

function TableSkeleton() {
  return (
    <div className="space-y-3">
      {Array.from({ length: 5 }).map((_, i) => (
        <div key={i} className="flex items-center gap-4">
          <Skeleton className="h-8 flex-1" />
          <Skeleton className="h-8 w-16" />
          <Skeleton className="h-8 w-16" />
          <Skeleton className="h-8 w-20" />
          <Skeleton className="h-8 w-24" />
          <Skeleton className="h-8 w-8" />
        </div>
      ))}
    </div>
  );
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
