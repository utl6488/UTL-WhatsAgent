"use client";

import { useState, useCallback, useRef } from "react";

const MOCK_RESPONSES = [
  "I'd be happy to help you with that! Based on the information in our knowledge base, here's what I found...",
  "Let me look into that for you. According to our documentation, the process involves the following steps...",
  "Great question! Here's a comprehensive answer based on your company's configured knowledge base and guidelines...",
  "Thank you for reaching out. I can assist you with that inquiry. Here's the relevant information...",
];

interface UseTestAiReturn {
  response: string;
  isStreaming: boolean;
  testMessage: (message: string) => void;
  clear: () => void;
}

/**
 * Simulates AI streaming responses for the test sandbox.
 * In production, this would call the actual AI endpoint with SSE/streaming.
 */
export function useTestAi(): UseTestAiReturn {
  const [response, setResponse] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const timeoutRef = useRef<NodeJS.Timeout | null>(null);
  const intervalRef = useRef<NodeJS.Timeout | null>(null);

  const clear = useCallback(() => {
    if (timeoutRef.current) clearTimeout(timeoutRef.current);
    if (intervalRef.current) clearInterval(intervalRef.current);
    setResponse("");
    setIsStreaming(false);
  }, []);

  const testMessage = useCallback(
    (message: string) => {
      clear();
      if (!message.trim()) return;

      setIsStreaming(true);
      setResponse("");

      const mockText =
        MOCK_RESPONSES[Math.floor(Math.random() * MOCK_RESPONSES.length)];
      let index = 0;

      // Simulate streaming with a typewriter effect
      intervalRef.current = setInterval(() => {
        if (index < mockText.length) {
          setResponse((prev) => prev + mockText[index]);
          index++;
        } else {
          if (intervalRef.current) clearInterval(intervalRef.current);
          setIsStreaming(false);
        }
      }, 20);
    },
    [clear]
  );

  return { response, isStreaming, testMessage, clear };
}
