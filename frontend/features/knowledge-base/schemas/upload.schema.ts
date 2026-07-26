import { z } from "zod";

const MAX_FILE_SIZE = 50 * 1024 * 1024; // 50MB
const ACCEPTED_TYPES = [
  "application/pdf",
  "text/plain",
  "text/markdown",
  "text/csv",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
];

export const uploadSchema = z.object({
  files: z
    .array(z.instanceof(File))
    .min(1, "At least one file is required")
    .refine(
      (files) => files.every((f) => f.size <= MAX_FILE_SIZE),
      "File exceeds 50MB limit"
    )
    .refine(
      (files) =>
        files.every(
          (f) => ACCEPTED_TYPES.includes(f.type) || f.name.endsWith(".md")
        ),
      "Unsupported file type"
    ),
});

export const ACCEPTED_FILE_EXTENSIONS = [
  ".pdf",
  ".txt",
  ".md",
  ".docx",
  ".csv",
];

export const ACCEPTED_MIME_TYPES = ACCEPTED_TYPES;

export type UploadFormData = z.infer<typeof uploadSchema>;
