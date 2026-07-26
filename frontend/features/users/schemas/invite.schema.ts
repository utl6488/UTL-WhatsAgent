import { z } from "zod";

export const inviteUserSchema = z.object({
  email: z.string().email("Invalid email address"),
  role: z.string().min(1, "Role is required"),
});

export type InviteUserFormData = z.infer<typeof inviteUserSchema>;
