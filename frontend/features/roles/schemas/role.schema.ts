import { z } from "zod";

export const roleSchema = z.object({
  name: z.string().min(2, "Name must be at least 2 characters"),
  description: z.string().optional(),
  permissions: z.array(z.string()),
});

export type RoleFormData = z.infer<typeof roleSchema>;
