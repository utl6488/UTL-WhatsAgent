import { describe, expect, it } from "vitest";

import { normalizeMetaWebhook, type AccountResolver } from "./normalizer.js";

const resolver: AccountResolver = {
  async resolve(phoneNumberId: string) {
    if (phoneNumberId === "PHONE_A") {
      return { companyId: "company-a", whatsappAccountId: "acct-a" };
    }
    return null;
  },
};

const textPayload = {
  entry: [
    {
      id: "webhook-1",
      changes: [
        {
          value: {
            metadata: { phone_number_id: "PHONE_A", display_phone_number: "+15551230000" },
            contacts: [{ wa_id: "15555550100", profile: { name: "Alice" } }],
            messages: [
              {
                from: "15555550100",
                id: "wamid.abc",
                timestamp: "1721770000",
                type: "text",
                text: { body: "hello" },
              },
            ],
          },
        },
      ],
    },
  ],
};

const statusPayload = {
  entry: [
    {
      id: "webhook-2",
      changes: [
        {
          value: {
            metadata: { phone_number_id: "PHONE_A" },
            statuses: [
              {
                id: "wamid.abc",
                status: "delivered",
                timestamp: "1721770010",
                recipient_id: "15555550100",
              },
            ],
          },
        },
      ],
    },
  ],
};

const mediaPayload = {
  entry: [
    {
      id: "webhook-3",
      changes: [
        {
          value: {
            metadata: { phone_number_id: "PHONE_A" },
            contacts: [{ wa_id: "15555550100" }],
            messages: [
              {
                from: "15555550100",
                id: "wamid.media",
                timestamp: "1721770020",
                type: "image",
                image: { id: "media-1", mime_type: "image/jpeg", sha256: "abc" },
              },
            ],
          },
        },
      ],
    },
  ],
};

describe("normalizeMetaWebhook", () => {
  it("normalizes a text message into an InboundMessageEnvelope", async () => {
    const result = await normalizeMetaWebhook(textPayload, "evt-1", resolver);
    expect(result.messages).toHaveLength(1);
    const msg = result.messages[0]!;
    expect(msg.company_id).toBe("company-a");
    expect(msg.whatsapp_account_id).toBe("acct-a");
    expect(msg.conversation_key).toEqual({ wa_id: "15555550100", contact_name: "Alice" });
    expect(msg.message.type).toBe("text");
    expect(msg.message.text).toBe("hello");
    expect(msg.message.wamid).toBe("wamid.abc");
    expect(result.statuses).toHaveLength(0);
    expect(result.unresolvedPhoneNumberIds).toHaveLength(0);
  });

  it("normalizes status callbacks", async () => {
    const result = await normalizeMetaWebhook(statusPayload, "evt-2", resolver);
    expect(result.statuses).toHaveLength(1);
    expect(result.statuses[0]!.status).toBe("delivered");
    expect(result.statuses[0]!.wamid).toBe("wamid.abc");
    expect(result.messages).toHaveLength(0);
  });

  it("extracts media details for image messages", async () => {
    const result = await normalizeMetaWebhook(mediaPayload, "evt-3", resolver);
    expect(result.messages).toHaveLength(1);
    expect(result.messages[0]!.message.media).toEqual({
      id: "media-1",
      mime_type: "image/jpeg",
      sha256: "abc",
    });
  });

  it("records unresolved phone_number_ids without throwing", async () => {
    const orphan = {
      entry: [
        {
          changes: [
            {
              value: {
                metadata: { phone_number_id: "PHONE_UNKNOWN" },
                messages: [
                  { from: "x", id: "wamid.x", timestamp: "0", type: "text" },
                ],
              },
            },
          ],
        },
      ],
    };
    const result = await normalizeMetaWebhook(orphan, "evt-4", resolver);
    expect(result.messages).toHaveLength(0);
    expect(result.unresolvedPhoneNumberIds).toEqual(["PHONE_UNKNOWN"]);
  });
});
