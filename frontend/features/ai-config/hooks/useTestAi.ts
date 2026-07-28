"use client";

import { useState, useCallback, useRef } from "react";
import { apiFetch } from "@/lib/api/client";

interface UseTestAiReturn {
  response: string;
  isStreaming: boolean;
  testMessage: (message: string) => void;
  clear: () => void;
}

/**
 * Calls the AI test endpoint and streams the response.
 * Falls back to a simple fetch if streaming is not supported.
 */
export function useTestAi(): UseTestAiReturn {
  const [response, setResponse] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const clear = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    setResponse("");
    setIsStreaming(false);
  }, []);

  const testMessage = useCallback(
    async (message: string) => {
      clear();
      if (!message.trim()) return;

      setIsStreaming(true);
      setResponse("");

      const controller = new AbortController();
      abortRef.current = controller;

      try {
        const result = await apiFetch<{ response: string }>("/api/v1/ai/test", {
          method: "POST",
          body: JSON.stringify({ message }),
          signal: controller.signal,
        });

        setResponse(result.response || "No response received");
      } catch (err) {
        if ((err as Error).name !== "AbortError") {
          setResponse(`Error: ${(err as Error).message || "Failed to get AI response"}`);
        }
      } finally {
        setIsStreaming(false);
      }
    },
    [clear]
  );

  return { response, isStreaming, testMessage, clear };
}
