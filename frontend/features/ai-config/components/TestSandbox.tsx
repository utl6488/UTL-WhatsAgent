"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card } from "@/components/ui/card";
import { Send, Trash2, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { useTestAi } from "../hooks/useTestAi";

export function TestSandbox() {
  const [message, setMessage] = useState("");
  const { response, isStreaming, testMessage, clear } = useTestAi();

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!message.trim()) return;
    testMessage(message);
  }

  return (
    <div className="space-y-2">
      <label className="text-sm font-medium">Test Sandbox</label>
      <Card className="p-4 space-y-4">
        <form onSubmit={handleSubmit} className="flex items-center gap-2">
          <Input
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Type a test message..."
            disabled={isStreaming}
          />
          <Button type="submit" size="sm" disabled={isStreaming || !message.trim()}>
            {isStreaming ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Send className="size-4" />
            )}
            <span className="sr-only">Send</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              clear();
              setMessage("");
            }}
            disabled={!response && !message}
          >
            <Trash2 className="size-4" />
            <span className="sr-only">Clear</span>
          </Button>
        </form>

        {(response || isStreaming) && (
          <div
            className={cn(
              "rounded-lg border bg-muted/50 p-3 text-sm",
              "min-h-[60px] whitespace-pre-wrap"
            )}
          >
            {response}
            {isStreaming && (
              <span className="inline-block w-1.5 h-4 ml-0.5 animate-pulse bg-foreground/70" />
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
