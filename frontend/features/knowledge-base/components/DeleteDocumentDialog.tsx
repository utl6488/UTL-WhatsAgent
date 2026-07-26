"use client";

import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Loader2 } from "lucide-react";
import { useDeleteDocument } from "../hooks/useDeleteDocument";
import type { KbDocument } from "../types";

interface DeleteDocumentDialogProps {
  document: KbDocument | null;
  onClose: () => void;
}

/**
 * Delete requires typed confirmation — user must type the document name
 * before the delete action is enabled.
 */
export function DeleteDocumentDialog({
  document,
  onClose,
}: DeleteDocumentDialogProps) {
  const [confirmation, setConfirmation] = useState("");
  const { mutate, isPending } = useDeleteDocument();

  const isConfirmed =
    !!document && confirmation.trim() === document.name.trim();

  const handleDelete = () => {
    if (!document || !isConfirmed) return;

    mutate(document.id, {
      onSuccess: () => {
        setConfirmation("");
        onClose();
      },
    });
  };

  const handleOpenChange = (open: boolean) => {
    if (!open) {
      setConfirmation("");
      onClose();
    }
  };

  return (
    <Dialog open={!!document} onOpenChange={handleOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete Document</DialogTitle>
          <DialogDescription>
            This action cannot be undone. This will permanently delete the
            document and all its chunks.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-2 py-2">
          <Label htmlFor="delete-confirmation">
            Type <span className="font-semibold">{document?.name}</span> to
            confirm
          </Label>
          <Input
            id="delete-confirmation"
            value={confirmation}
            onChange={(e) => setConfirmation(e.target.value)}
            placeholder={document?.name}
            autoComplete="off"
          />
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => handleOpenChange(false)}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            onClick={handleDelete}
            disabled={!isConfirmed || isPending}
          >
            {isPending && <Loader2 className="size-4 animate-spin" />}
            Delete Document
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
