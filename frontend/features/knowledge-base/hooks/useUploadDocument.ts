"use client";

import { useCallback, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { toast } from "sonner";
import type { UploadEntry } from "../types";
import { getTenantId } from "@/stores/tenant.store";

/**
 * Custom hook that manages multi-file upload state using XMLHttpRequest
 * for per-file progress tracking.
 */
export function useUploadDocument() {
  const [uploads, setUploads] = useState<UploadEntry[]>([]);
  const queryClient = useQueryClient();
  const { currentCompanyId } = useCurrentTenant();

  const updateUpload = (index: number, patch: Partial<UploadEntry>) => {
    setUploads((prev) =>
      prev.map((entry, i) => (i === index ? { ...entry, ...patch } : entry))
    );
  };

  const uploadFile = useCallback(
    (file: File, index: number) => {
      const xhr = new XMLHttpRequest();
      const formData = new FormData();
      formData.append("file", file);

      xhr.upload.addEventListener("progress", (event) => {
        if (event.lengthComputable) {
          const progress = Math.round((event.loaded / event.total) * 100);
          updateUpload(index, { progress });
        }
      });

      xhr.addEventListener("load", () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          updateUpload(index, { progress: 100, status: "complete" });
          toast.success(`${file.name} uploaded successfully`);
          // Invalidate documents list
          queryClient.invalidateQueries({
            queryKey: qk.kb.documents(currentCompanyId ?? ""),
          });
        } else {
          let errorMessage = "Upload failed";
          try {
            const response = JSON.parse(xhr.responseText);
            errorMessage = response.message || errorMessage;
          } catch {
            // Ignore parse errors
          }
          updateUpload(index, { status: "failed", error: errorMessage });
          toast.error(`${file.name}: ${errorMessage}`);
        }
      });

      xhr.addEventListener("error", () => {
        updateUpload(index, { status: "failed", error: "Network error" });
        toast.error(`${file.name}: Network error`);
      });

      xhr.addEventListener("abort", () => {
        updateUpload(index, { status: "failed", error: "Upload cancelled" });
      });

      xhr.open("POST", "/api/v1/kb/documents");

      // Attach tenant header
      const tenantId = getTenantId();
      if (tenantId) {
        xhr.setRequestHeader("X-Company-Id", tenantId);
      }

      xhr.withCredentials = true;
      xhr.send(formData);
    },
    [currentCompanyId, queryClient]
  );

  const startUpload = useCallback(
    (files: File[]) => {
      const newEntries: UploadEntry[] = files.map((file) => ({
        file,
        progress: 0,
        status: "uploading" as const,
      }));

      setUploads((prev) => {
        const startIndex = prev.length;
        // Kick off uploads after setting state
        setTimeout(() => {
          files.forEach((file, i) => {
            uploadFile(file, startIndex + i);
          });
        }, 0);
        return [...prev, ...newEntries];
      });
    },
    [uploadFile]
  );

  const retryUpload = useCallback(
    (fileIndex: number) => {
      const entry = uploads[fileIndex];
      if (!entry || entry.status !== "failed") return;

      updateUpload(fileIndex, { progress: 0, status: "uploading", error: undefined });
      uploadFile(entry.file, fileIndex);
    },
    [uploads, uploadFile]
  );

  const clearCompleted = useCallback(() => {
    setUploads((prev) => prev.filter((entry) => entry.status !== "complete"));
  }, []);

  const hasActiveUploads = uploads.some((u) => u.status === "uploading");

  return {
    uploads,
    startUpload,
    retryUpload,
    clearCompleted,
    hasActiveUploads,
  };
}
