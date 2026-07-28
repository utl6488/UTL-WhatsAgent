"use client";

import { useQuery } from "@tanstack/react-query";
import { Sparkles, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api/client";

interface AiSuggestionsPanelProps {
  conversationId: string;
  onInsert: (text: string) => void;
}

/**
 * AI-suggested responses panel.
 * Fetches suggestions from the API based on conversation context.
 */
export function AiSuggestionsPanel({ conversationId, onInsert }: AiSuggestionsPanelProps) {
  const { data, isLoading } = useQuery<{ suggestions: string[] }>({
    queryKey: ["ai", "suggestions", conversationId],
    queryFn: () =>
      apiFetch(`/api/v1/conversations/${conversationId}/suggestions`),
    enabled: !!conversationId,
    staleTime: 30_000,
  });

  const suggestions = data?.suggestions ?? [];

  if (isLoading) {
    return (
      <div className="border-t border-border p-3">
        <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Loader2 className="size-3.5 animate-spin" />
          Loading suggestions...
        </div>
      </div>
    );
  }

  if (suggestions.length === 0) return null;

  return (
    <div className="border-t border-border p-3">
      <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
        <Sparkles className="size-3.5" />
        AI Suggestions
      </div>
      <div className="flex flex-wrap gap-2">
        {suggestions.map((suggestion, idx) => (
          <Button
            key={idx}
            variant="outline"
            size="sm"
            className="h-auto whitespace-normal px-2.5 py-1.5 text-left text-xs"
            onClick={() => onInsert(suggestion)}
          >
            {suggestion}
          </Button>
        ))}
      </div>
    </div>
  );
}
