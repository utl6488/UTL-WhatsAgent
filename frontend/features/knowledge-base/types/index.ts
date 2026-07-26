export type IndexStatus = "indexed" | "indexing" | "pending" | "failed" | "stale";

export interface KbDocument {
  id: string;
  name: string;
  fileType: string;
  size: number;
  status: IndexStatus;
  chunkCount: number;
  uploadedAt: string;
  lastIndexedAt: string | null;
}

export interface KbChunk {
  id: string;
  index: number;
  text: string;
  tokenCount: number;
  embeddingStatus: "embedded" | "pending" | "failed";
  metadata?: Record<string, unknown>;
}

export interface KbDocumentsResponse {
  data: KbDocument[];
  total: number;
  page: number;
  pageSize: number;
}

export interface KbChunksResponse {
  data: KbChunk[];
  total: number;
}

export interface UploadEntry {
  file: File;
  progress: number;
  status: "uploading" | "complete" | "failed";
  error?: string;
}
