// ---------------------------------------------------------------------------
// Centralized query key factory
// ---------------------------------------------------------------------------
// Usage: qk.conversations.list("company-123", { status: "open" })
// All keys are `as const` tuples for type-safe invalidation.

export const qk = {
  conversations: {
    all: ["conversations"] as const,
    list: (companyId: string, filters?: Record<string, unknown>) =>
      ["conversations", { companyId, ...filters }] as const,
    detail: (conversationId: string) =>
      ["conversations", "detail", conversationId] as const,
    messages: (conversationId: string) =>
      ["conversations", "messages", conversationId] as const,
  },

  kb: {
    all: ["kb"] as const,
    documents: (companyId: string) =>
      ["kb", "documents", companyId] as const,
    chunks: (documentId: string) => ["kb", "chunks", documentId] as const,
  },

  prompts: {
    all: ["prompts"] as const,
    list: (companyId: string) => ["prompts", "list", companyId] as const,
    detail: (promptId: string) => ["prompts", "detail", promptId] as const,
    versions: (promptId: string) =>
      ["prompts", "versions", promptId] as const,
  },

  analytics: {
    overview: (companyId: string, range?: unknown) =>
      ["analytics", "overview", companyId, range] as const,
    volume: (companyId: string, range?: unknown) =>
      ["analytics", "volume", companyId, range] as const,
    csat: (companyId: string, range?: unknown) =>
      ["analytics", "csat", companyId, range] as const,
    agents: (companyId: string) =>
      ["analytics", "agents", companyId] as const,
    intents: (companyId: string) =>
      ["analytics", "intents", companyId] as const,
  },

  usage: {
    tokens: (companyId: string, range?: unknown) =>
      ["usage", "tokens", companyId, range] as const,
    cost: (companyId: string) => ["usage", "cost", companyId] as const,
    alerts: (companyId: string) => ["usage", "alerts", companyId] as const,
  },

  billing: {
    summary: (companyId: string) =>
      ["billing", "summary", companyId] as const,
    invoices: (companyId: string) =>
      ["billing", "invoices", companyId] as const,
  },

  users: {
    all: ["users"] as const,
    list: (companyId: string) => ["users", "list", companyId] as const,
  },

  roles: {
    all: ["roles"] as const,
    list: (companyId: string) => ["roles", "list", companyId] as const,
  },

  notifications: {
    all: ["notifications"] as const,
    list: () => ["notifications", "list"] as const,
    preferences: () => ["notifications", "preferences"] as const,
  },

  logs: {
    all: ["logs"] as const,
    list: (companyId: string, filters?: Record<string, unknown>) =>
      ["logs", "list", companyId, filters] as const,
    detail: (logId: string) => ["logs", "detail", logId] as const,
  },

  ai: {
    settings: (companyId: string) =>
      ["ai", "settings", companyId] as const,
  },

  company: {
    detail: (companyId: string) =>
      ["company", "detail", companyId] as const,
  },

  whatsapp: {
    all: ["whatsapp"] as const,
    accounts: (companyId: string) =>
      ["whatsapp", "accounts", companyId] as const,
    detail: (accountId: string) =>
      ["whatsapp", "detail", accountId] as const,
  },
};
