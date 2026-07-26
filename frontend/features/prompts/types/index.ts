export interface Prompt {
  id: string;
  name: string;
  description: string;
  status: "draft" | "published";
  currentVersionId: string | null;
  publishedVersionId: string | null;
  createdAt: string;
  updatedAt: string;
  versionCount: number;
}

export interface PromptVersion {
  id: string;
  promptId: string;
  version: number;
  content: string;
  author: string;
  createdAt: string;
  isPublished: boolean;
}

export interface PromptsResponse {
  data: Prompt[];
}

export interface PromptDetailResponse {
  data: Prompt;
}

export interface PromptVersionsResponse {
  data: PromptVersion[];
}
