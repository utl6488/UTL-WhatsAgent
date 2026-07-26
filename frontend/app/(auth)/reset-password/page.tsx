import { Suspense } from "react";
import { AuthCard } from "@/features/auth/components/AuthCard";
import { ResetPasswordForm } from "@/features/auth/components/ResetPasswordForm";

export const metadata = {
  title: "Reset Password",
};

export default function ResetPasswordPage() {
  return (
    <AuthCard
      title="Set new password"
      description="Enter your new password below"
      footer={{
        text: "Remember your password?",
        linkText: "Sign in",
        href: "/login",
      }}
    >
      <Suspense fallback={<div className="text-center text-sm text-muted-foreground">Loading...</div>}>
        <ResetPasswordForm />
      </Suspense>
    </AuthCard>
  );
}
