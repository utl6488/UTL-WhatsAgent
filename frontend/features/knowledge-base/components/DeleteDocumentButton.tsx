"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DeleteDocumentDialog } from "./DeleteDocumentDialog";
import type { KbDocument } from "../types";

interface DeleteDocumentButtonProps {
  document: KbDocument;
  className?: string;
  /** If true, navigates back to /knowledge-base after delete */
  navigateOnDelete?: boolean;
}

export function DeleteDocumentButton({
  document,
  className,
  navigateOnDelete = true,
}: DeleteDocumentButtonProps) {
  const [showDialog, setShowDialog] = useState(false);
  const router = useRouter();

  return (
    <>
      <Button
        variant="destructive"
        size="sm"
        className={className}
        onClick={() => setShowDialog(true)}
      >
        <Trash2 className="size-4" />
        Delete
      </Button>

      {showDialog && (
        <DeleteDocumentDialog
          document={document}
          onClose={() => {
            setShowDialog(false);
            if (navigateOnDelete) {
              router.push("/knowledge-base");
            }
          }}
        />
      )}
    </>
  );
}
