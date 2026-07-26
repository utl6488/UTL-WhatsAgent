"use client";

import { useCallback, useState, useRef } from "react";
import { Upload, FileWarning } from "lucide-react";
import { cn } from "@/lib/utils";
import { toast } from "sonner";
import {
  ACCEPTED_FILE_EXTENSIONS,
  ACCEPTED_MIME_TYPES,
} from "../schemas/upload.schema";

const MAX_FILE_SIZE = 50 * 1024 * 1024; // 50MB

interface KbUploadDropzoneProps {
  onFilesSelected: (files: File[]) => void;
  className?: string;
}

export function KbUploadDropzone({
  onFilesSelected,
  className,
}: KbUploadDropzoneProps) {
  const [isDragOver, setIsDragOver] = useState(false);
  const [rejectedMessage, setRejectedMessage] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const validateFiles = useCallback(
    (files: File[]): { accepted: File[]; rejected: string[] } => {
      const accepted: File[] = [];
      const rejected: string[] = [];

      for (const file of files) {
        const isValidType =
          ACCEPTED_MIME_TYPES.includes(file.type) ||
          file.name.endsWith(".md");
        const isValidSize = file.size <= MAX_FILE_SIZE;

        if (!isValidType) {
          rejected.push(
            `${file.name}: unsupported file type. Accepted: ${ACCEPTED_FILE_EXTENSIONS.join(", ")}`
          );
        } else if (!isValidSize) {
          rejected.push(`${file.name}: exceeds 50MB size limit`);
        } else {
          accepted.push(file);
        }
      }

      return { accepted, rejected };
    },
    []
  );

  const handleFiles = useCallback(
    (fileList: FileList | null) => {
      if (!fileList || fileList.length === 0) return;

      const files = Array.from(fileList);
      const { accepted, rejected } = validateFiles(files);

      if (rejected.length > 0) {
        setRejectedMessage(rejected.join("\n"));
        rejected.forEach((msg) => toast.error(msg));
      } else {
        setRejectedMessage(null);
      }

      if (accepted.length > 0) {
        onFilesSelected(accepted);
      }
    },
    [onFilesSelected, validateFiles]
  );

  const handleDrop = useCallback(
    (e: React.DragEvent<HTMLDivElement>) => {
      e.preventDefault();
      setIsDragOver(false);
      handleFiles(e.dataTransfer.files);
    },
    [handleFiles]
  );

  const handleDragOver = useCallback((e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(true);
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
  }, []);

  const handleClick = () => {
    inputRef.current?.click();
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    handleFiles(e.target.files);
    // Reset input so same file can be selected again
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  };

  return (
    <div className={cn("space-y-2", className)}>
      <div
        role="button"
        tabIndex={0}
        onClick={handleClick}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            handleClick();
          }
        }}
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed p-8 text-center transition-colors",
          isDragOver
            ? "border-primary bg-primary/5"
            : "border-muted-foreground/25 hover:border-primary/50 hover:bg-muted/50"
        )}
        aria-label="Drop files here or click to browse"
      >
        <Upload className="size-8 text-muted-foreground" />
        <div className="space-y-1">
          <p className="text-sm font-medium">
            Drop files here or click to browse
          </p>
          <p className="text-xs text-muted-foreground">
            Supported: {ACCEPTED_FILE_EXTENSIONS.join(", ")} (max 50MB)
          </p>
        </div>
      </div>

      {rejectedMessage && (
        <div className="flex items-start gap-2 rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          <FileWarning className="mt-0.5 size-4 shrink-0" />
          <pre className="whitespace-pre-wrap font-sans">{rejectedMessage}</pre>
        </div>
      )}

      <input
        ref={inputRef}
        type="file"
        multiple
        accept={ACCEPTED_FILE_EXTENSIONS.join(",")}
        onChange={handleInputChange}
        className="sr-only"
        aria-hidden="true"
        tabIndex={-1}
      />
    </div>
  );
}
