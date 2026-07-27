import { AuthCard } from "@/features/auth/components/AuthCard";
import { RegisterForm } from "@/features/auth/components/RegisterForm";

export const metadata = {
  title: "Create Account",
};

export default function RegisterPage() {
  return (
    <AuthCard
      title="Create your account"
      description="Get started with UTL-WhatsAgent"
    >
      <RegisterForm />
    </AuthCard>
  );
}
