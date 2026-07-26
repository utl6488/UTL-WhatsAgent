import { z } from "zod";

export const forgotSchema = z.object({
  email: z.string().email("Please enter a valid email address"),
});

export type ForgotFormData = z.infer<typeof forgotSchema>;
