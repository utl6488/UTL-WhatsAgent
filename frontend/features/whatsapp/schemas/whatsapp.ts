import { z } from "zod";

export const cloudApiAccountSchema = z.object({
  display_name: z.string().min(1, "Display name is required"),
  channel_type: z.literal("cloud_api"),
  phone_number_id: z.string().min(1, "Phone Number ID is required"),
  waba_id: z.string().min(1, "WABA ID is required"),
  access_token: z.string().min(1, "Access token is required"),
});

export const qrWebAccountSchema = z.object({
  display_name: z.string().min(1, "Display name is required"),
  channel_type: z.literal("qr_web"),
  risk_ack_at: z.string().min(1, "Risk acknowledgement timestamp is required"),
});

export const createAccountSchema = z.discriminatedUnion("channel_type", [
  cloudApiAccountSchema,
  qrWebAccountSchema,
]);

export type CloudApiAccountFormData = z.infer<typeof cloudApiAccountSchema>;
export type QrWebAccountFormData = z.infer<typeof qrWebAccountSchema>;
export type CreateAccountFormData = z.infer<typeof createAccountSchema>;
