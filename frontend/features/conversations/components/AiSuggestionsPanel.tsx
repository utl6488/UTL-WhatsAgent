"use client";

import { Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";

interface AiSuggestionsPanelProps {
  onInsert: (text: string) => void;
}

/**
 * AI-suggested responses panel (placeholder for now).
 * Clicking a suggestion inserts it into the composer.
 */
export function AiSuggestionsPanel({ onInsert }: AiSuggestionsPanelProps) {
  // Placeholder suggestions — will be replaced with real AI suggestions
  const suggestions = [
    "Thank you for reaching out! Let me help you with that.",
    "I understand your concern. Let me look into this for you.",
    "Is there anything else I can help you with?",
  ];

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
