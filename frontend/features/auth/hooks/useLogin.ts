"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/stores/auth.store";

export function useLogin() {
  const router = useRouter();
  const login = useAuthStore((state) => state.login);
  const isLoading = useAuthStore((state) => state.isLoading);
  const [error, setError] = useState<string | null>(null);

  const handleLogin = async (email: string, password: string) => {
    setError(null);
    try {
      await login(email, password);
      // Refresh clears the client-side router cache so the server
      // re-evaluates the session cookie set during login.
      router.refresh();
      router.push("/conversations");
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Login failed";
      setError(message);
    }
  };

  return { login: handleLogin, isLoading, error };
}
