"use client";

import { useReducer, useMemo } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import {
  useNotificationPreferences,
  useUpdateNotificationPreferences,
} from "../hooks/useNotificationPreferences";
import type { NotificationPreference, NotificationType } from "../types";

// ---------------------------------------------------------------------------
// Event type display labels
// ---------------------------------------------------------------------------

const EVENT_TYPE_LABELS: Record<NotificationType, string> = {
  new_message: "New Message",
  handoff: "Handoff to Agent",
  user_invited: "User Invited",
  kb_indexed: "Knowledge Base Indexed",
  prompt_published: "Prompt Published",
  usage_alert: "Usage Alert",
  system: "System",
};

const DEFAULT_PREFERENCES: NotificationPreference[] = [
  { eventType: "new_message", inApp: true, email: false },
  { eventType: "handoff", inApp: true, email: false },
  { eventType: "user_invited", inApp: true, email: false },
  { eventType: "kb_indexed", inApp: true, email: false },
  { eventType: "prompt_published", inApp: true, email: false },
  { eventType: "usage_alert", inApp: true, email: false },
  { eventType: "system", inApp: true, email: false },
];

// ---------------------------------------------------------------------------
// Local edits reducer — tracks user overrides on top of server data
// ---------------------------------------------------------------------------

type EditKey = `${NotificationType}:${"inApp" | "email"}`;
type EditsState = Partial<Record<EditKey, boolean>>;

type EditsAction = {
  type: "toggle";
  eventType: NotificationType;
  channel: "inApp" | "email";
  checked: boolean;
} | { type: "reset" };

function editsReducer(state: EditsState, action: EditsAction): EditsState {
  if (action.type === "reset") return {};
  const key: EditKey = `${action.eventType}:${action.channel}`;
  return { ...state, [key]: action.checked };
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

export function NotificationPreferencesForm() {
  const { data, isLoading } = useNotificationPreferences();
  const updatePrefs = useUpdateNotificationPreferences();
  const [edits, dispatch] = useReducer(editsReducer, {});

  // Merge server preferences with local edits
  const preferences = useMemo(() => {
    const base = data?.preferences ?? DEFAULT_PREFERENCES;
    return base.map((pref) => ({
      ...pref,
      inApp: edits[`${pref.eventType}:inApp`] ?? pref.inApp,
      email: edits[`${pref.eventType}:email`] ?? pref.email,
    }));
  }, [data, edits]);

  function handleToggle(
    eventType: NotificationType,
    channel: "inApp" | "email",
    checked: boolean
  ) {
    dispatch({ type: "toggle", eventType, channel, checked });
  }

  async function handleSave() {
    try {
      await updatePrefs.mutateAsync(preferences);
      dispatch({ type: "reset" });
      toast.success("Notification preferences saved");
    } catch {
      toast.error("Failed to save preferences");
    }
  }

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-8">
        <Loader2 className="size-5 animate-spin text-muted-foreground" />
      </div>
    );
  }

  return (
    <Card className="p-6">
      <div className="mb-4">
        <h3 className="text-base font-medium">Notification Preferences</h3>
        <p className="text-sm text-muted-foreground">
          Choose how you want to be notified for each event type.
        </p>
      </div>

      {/* Column headers */}
      <div className="mb-3 grid grid-cols-[1fr_80px_80px] items-center gap-4 border-b pb-2">
        <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
          Event
        </span>
        <span className="text-center text-xs font-medium uppercase tracking-wider text-muted-foreground">
          In-App
        </span>
        <span className="text-center text-xs font-medium uppercase tracking-wider text-muted-foreground">
          Email
        </span>
      </div>

      {/* Preference rows */}
      <div className="space-y-3">
        {preferences.map((pref) => (
          <div
            key={pref.eventType}
            className="grid grid-cols-[1fr_80px_80px] items-center gap-4"
          >
            <Label className="text-sm font-normal">
              {EVENT_TYPE_LABELS[pref.eventType] ?? pref.eventType}
            </Label>
            <div className="flex justify-center">
              <Switch
                checked={pref.inApp}
                onCheckedChange={(checked: boolean) =>
                  handleToggle(pref.eventType, "inApp", checked)
                }
                size="sm"
              />
            </div>
            <div className="flex justify-center">
              <Switch
                checked={pref.email}
                onCheckedChange={(checked: boolean) =>
                  handleToggle(pref.eventType, "email", checked)
                }
                size="sm"
              />
            </div>
          </div>
        ))}
      </div>

      {/* Save button */}
      <div className="mt-6 flex justify-end">
        <Button onClick={handleSave} disabled={updatePrefs.isPending}>
          {updatePrefs.isPending && (
            <Loader2 className="mr-2 size-4 animate-spin" />
          )}
          Save Preferences
        </Button>
      </div>
    </Card>
  );
}
