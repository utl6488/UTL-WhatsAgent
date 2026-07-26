"use client";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import type { FallbackBehavior } from "../types";

interface FallbackBehaviorFormProps {
  value: FallbackBehavior;
  onChange: (value: FallbackBehavior) => void;
}

export function FallbackBehaviorForm({
  value,
  onChange,
}: FallbackBehaviorFormProps) {
  return (
    <div className="space-y-4">
      <label className="text-sm font-medium">Fallback Behavior</label>
      <p className="text-xs text-muted-foreground">
        Configure what happens when the AI cannot answer a question.
      </p>

      <div className="space-y-3">
        <div className="space-y-1.5">
          <Label htmlFor="fallback-action">Action</Label>
          <Select
            value={value.action}
            onValueChange={(action) => {
              if (action) {
                onChange({
                  ...value,
                  action: action as FallbackBehavior["action"],
                });
              }
            }}
          >
            <SelectTrigger id="fallback-action" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="handoff_to_agent">
                Hand off to human agent
              </SelectItem>
              <SelectItem value="generic_message">
                Send generic message
              </SelectItem>
              <SelectItem value="retry">Retry with different prompt</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="max-retries">Max Retries</Label>
          <Input
            id="max-retries"
            type="number"
            min={0}
            max={5}
            value={value.maxRetries}
            onChange={(e) =>
              onChange({ ...value, maxRetries: parseInt(e.target.value) || 0 })
            }
            className="w-24"
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="fallback-message">Fallback Message</Label>
          <Textarea
            id="fallback-message"
            value={value.fallbackMessage}
            onChange={(e) =>
              onChange({ ...value, fallbackMessage: e.target.value })
            }
            placeholder="I'm sorry, I couldn't find an answer. Let me connect you with a human agent."
            rows={3}
          />
        </div>
      </div>
    </div>
  );
}
