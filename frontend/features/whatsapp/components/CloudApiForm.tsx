"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCreateWhatsappAccount } from "../hooks/useCreateWhatsappAccount";
import {
  cloudApiAccountSchema,
  type CloudApiAccountFormData,
} from "../schemas/whatsapp";

interface CloudApiFormProps {
  onSuccess: () => void;
  onCancel: () => void;
}

export function CloudApiForm({ onSuccess, onCancel }: CloudApiFormProps) {
  const createMutation = useCreateWhatsappAccount();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<CloudApiAccountFormData>({
    resolver: zodResolver(cloudApiAccountSchema),
    defaultValues: {
      channel_type: "cloud_api",
      display_name: "",
      phone_number_id: "",
      waba_id: "",
      access_token: "",
    },
  });

  const onSubmit = (data: CloudApiAccountFormData) => {
    createMutation.mutate(data, { onSuccess });
  };

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
      <div className="space-y-2">
        <Label htmlFor="display_name">Display Name</Label>
        <Input
          id="display_name"
          placeholder="e.g. Support Line"
          {...register("display_name")}
        />
        {errors.display_name && (
          <p className="text-sm text-destructive">
            {errors.display_name.message}
          </p>
        )}
      </div>

      <div className="space-y-2">
        <Label htmlFor="phone_number_id">Phone Number ID</Label>
        <Input
          id="phone_number_id"
          placeholder="Meta Phone Number ID"
          {...register("phone_number_id")}
        />
        {errors.phone_number_id && (
          <p className="text-sm text-destructive">
            {errors.phone_number_id.message}
          </p>
        )}
      </div>

      <div className="space-y-2">
        <Label htmlFor="waba_id">WABA ID</Label>
        <Input
          id="waba_id"
          placeholder="WhatsApp Business Account ID"
          {...register("waba_id")}
        />
        {errors.waba_id && (
          <p className="text-sm text-destructive">{errors.waba_id.message}</p>
        )}
      </div>

      <div className="space-y-2">
        <Label htmlFor="access_token">Access Token</Label>
        <Input
          id="access_token"
          type="password"
          placeholder="Permanent access token"
          {...register("access_token")}
        />
        {errors.access_token && (
          <p className="text-sm text-destructive">
            {errors.access_token.message}
          </p>
        )}
      </div>

      <div className="flex justify-end gap-2 pt-2">
        <Button type="button" variant="outline" onClick={onCancel}>
          Back
        </Button>
        <Button
          type="submit"
          disabled={isSubmitting || createMutation.isPending}
        >
          {createMutation.isPending ? "Connecting..." : "Connect"}
        </Button>
      </div>
    </form>
  );
}
