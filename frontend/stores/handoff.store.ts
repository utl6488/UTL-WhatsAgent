"use client";

import { create } from "zustand";

// ---------------------------------------------------------------------------
// Handoff (agent takeover) UI state
// ---------------------------------------------------------------------------

interface HandoffState {
  takingOverConversationId: string | null;
  draftMessage: string;
}

interface HandoffActions {
  startHandoff: (conversationId: string) => void;
  cancelHandoff: () => void;
  setDraftMessage: (msg: string) => void;
}

export const useHandoffStore = create<HandoffState & HandoffActions>()(
  (set) => ({
    takingOverConversationId: null,
    draftMessage: "",

    startHandoff: (conversationId) =>
      set({ takingOverConversationId: conversationId, draftMessage: "" }),

    cancelHandoff: () =>
      set({ takingOverConversationId: null, draftMessage: "" }),

    setDraftMessage: (msg) => set({ draftMessage: msg }),
  })
);
