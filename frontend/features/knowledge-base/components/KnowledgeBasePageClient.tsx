"use client";

import { useRef } from "react";
import { PageHeader } from "@/components/layout/PageHeader";
import { KbDocumentTable } from "./KbDocumentTable";
import { KbUploadDropzone } from "./KbUploadDropzone";
import { KbUploadProgressList } from "./KbUploadProgressList";
import { useUploadDocument } from "../hooks/useUploadDocument";

export function KnowledgeBasePageClient() {
  const { uploads, startUpload, retryUpload, clearCompleted } =
    useUploadDocument();
  const dropzoneRef = useRef<HTMLDivElement>(null);

  const scrollToDropzone = () => {
    dropzoneRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Knowledge Base"
        description="Upload and manage documents for AI context."
      />

      {/* Upload dropzone */}
      <div ref={dropzoneRef}>
        <KbUploadDropzone onFilesSelected={startUpload} />
      </div>

      {/* Upload progress list */}
      {uploads.length > 0 && (
        <KbUploadProgressList
          uploads={uploads}
          onRetry={retryUpload}
          onClearCompleted={clearCompleted}
        />
      )}

      {/* Documents table */}
      <KbDocumentTable onUploadClick={scrollToDropzone} />
    </div>
  );
}
