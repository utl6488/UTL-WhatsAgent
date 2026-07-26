// Knowledge Base feature barrel export
export { KnowledgeBasePageClient } from "./components/KnowledgeBasePageClient";
export { DocumentDetailPageClient } from "./components/DocumentDetailPageClient";
export { KbDocumentTable } from "./components/KbDocumentTable";
export { KbUploadDropzone } from "./components/KbUploadDropzone";
export { KbUploadProgressList } from "./components/KbUploadProgressList";
export { KbDocumentDetail } from "./components/KbDocumentDetail";
export { KbChunkList } from "./components/KbChunkList";
export { KbChunkViewer } from "./components/KbChunkViewer";
export { IndexStatusBadge } from "./components/IndexStatusBadge";
export { ReindexButton } from "./components/ReindexButton";
export { useKbDocuments } from "./hooks/useKbDocuments";
export { useUploadDocument } from "./hooks/useUploadDocument";
export { useDeleteDocument } from "./hooks/useDeleteDocument";
export { useKbChunks } from "./hooks/useKbChunks";
export { useReindexDocument } from "./hooks/useReindexDocument";
export { useIndexingProgress } from "./hooks/useIndexingProgress";
export type { KbDocument, KbChunk, IndexStatus, UploadEntry } from "./types";
