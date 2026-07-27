"use client";

import { Phone, Mail, MessageSquare, Calendar } from "lucide-react";
import type { ConversationDetail } from "../types";

interface CustomerPanelProps {
  conversation: ConversationDetail;
}

/**
 * Customer info side panel showing name, phone, email, and conversation history summary.
 */
export function CustomerPanel({ conversation }: CustomerPanelProps) {
  const { customer } = conversation;

  return (
    <div className="border-l border-border p-4">
      <h3 className="mb-3 text-sm font-semibold">Customer Info</h3>
      <div className="space-y-3">
        {/* Name */}
        <div>
          <p className="text-sm font-medium">
            {customer.name || "Unknown"}
          </p>
        </div>

        {/* Phone */}
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <Phone className="size-3.5" />
          <span>{customer.phone}</span>
        </div>

        {/* Email */}
        {customer.email && (
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <Mail className="size-3.5" />
            <span>{customer.email}</span>
          </div>
        )}

        {/* Stats */}
        <div className="border-t border-border pt-3">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <MessageSquare className="size-3.5" />
            <span>{customer.totalConversations} conversations</span>
          </div>
          <div className="mt-1.5 flex items-center gap-2 text-xs text-muted-foreground">
            <Calendar className="size-3.5" />
            <span>
              First contact:{" "}
              {new Date(customer.firstContactAt).toLocaleDateString()}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
