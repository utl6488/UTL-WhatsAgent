import { apiFetch } from "./client";

// ---------------------------------------------------------------------------
// Typed endpoint helpers
// ---------------------------------------------------------------------------
// As the generated types (from openapi-typescript) become available,
// these will be properly typed against the OpenAPI spec.

export const endpoints = {
  // -------------------------------------------------------------------------
  // Auth
  // -------------------------------------------------------------------------
  auth: {
    login: (data: { email: string; password: string }) =>
      apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    logout: () => apiFetch("/api/auth/logout", { method: "POST" }),
    refresh: () => apiFetch("/api/auth/refresh", { method: "POST" }),
    session: () => apiFetch("/api/auth/session"),
  },

  // -------------------------------------------------------------------------
  // Users
  // -------------------------------------------------------------------------
  users: {
    list: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/users${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    invite: (data: unknown) =>
      apiFetch("/api/v1/users/invite", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    update: (id: string, data: unknown) =>
      apiFetch(`/api/v1/users/${id}`, {
        method: "PATCH",
        body: JSON.stringify(data),
      }),
    delete: (id: string) =>
      apiFetch(`/api/v1/users/${id}`, { method: "DELETE" }),
  },

  // -------------------------------------------------------------------------
  // Roles
  // -------------------------------------------------------------------------
  roles: {
    list: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/roles${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    create: (data: unknown) =>
      apiFetch("/api/v1/roles", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    update: (id: string, data: unknown) =>
      apiFetch(`/api/v1/roles/${id}`, {
        method: "PATCH",
        body: JSON.stringify(data),
      }),
    delete: (id: string) =>
      apiFetch(`/api/v1/roles/${id}`, { method: "DELETE" }),
  },

  // -------------------------------------------------------------------------
  // Conversations
  // -------------------------------------------------------------------------
  conversations: {
    list: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/conversations${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    detail: (id: string) => apiFetch(`/api/v1/conversations/${id}`),
    messages: (id: string, params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/conversations/${id}/messages${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    send: (id: string, data: unknown) =>
      apiFetch(`/api/v1/conversations/${id}/messages`, {
        method: "POST",
        body: JSON.stringify(data),
      }),
    assign: (id: string, data: unknown) =>
      apiFetch(`/api/v1/conversations/${id}/assign`, {
        method: "POST",
        body: JSON.stringify(data),
      }),
    handoff: (id: string) =>
      apiFetch(`/api/v1/conversations/${id}/handoff`, { method: "POST" }),
    release: (id: string) =>
      apiFetch(`/api/v1/conversations/${id}/release`, { method: "POST" }),
    markRead: (id: string) =>
      apiFetch(`/api/v1/conversations/${id}/read`, { method: "POST" }),
    close: (id: string) =>
      apiFetch(`/api/v1/conversations/${id}/close`, { method: "POST" }),
  },

  // -------------------------------------------------------------------------
  // Knowledge Base
  // -------------------------------------------------------------------------
  knowledgeBase: {
    documents: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/kb/documents${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    upload: (formData: FormData) =>
      apiFetch("/api/v1/kb/documents", {
        method: "POST",
        body: formData,
        headers: {}, // Let browser set Content-Type for FormData
      }),
    detail: (id: string) => apiFetch(`/api/v1/kb/documents/${id}`),
    delete: (id: string) =>
      apiFetch(`/api/v1/kb/documents/${id}`, { method: "DELETE" }),
    reindex: (id: string) =>
      apiFetch(`/api/v1/kb/documents/${id}/reindex`, { method: "POST" }),
    chunks: (documentId: string, params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/kb/documents/${documentId}/chunks${params ? "?" + new URLSearchParams(params) : ""}`
      ),
  },

  // -------------------------------------------------------------------------
  // Prompts
  // -------------------------------------------------------------------------
  prompts: {
    list: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/prompts${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    detail: (id: string) => apiFetch(`/api/v1/prompts/${id}`),
    create: (data: unknown) =>
      apiFetch("/api/v1/prompts", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    update: (id: string, data: unknown) =>
      apiFetch(`/api/v1/prompts/${id}`, {
        method: "PATCH",
        body: JSON.stringify(data),
      }),
    delete: (id: string) =>
      apiFetch(`/api/v1/prompts/${id}`, { method: "DELETE" }),
    versions: (id: string) => apiFetch(`/api/v1/prompts/${id}/versions`),
    publish: (_id: string, versionId: string) =>
      apiFetch(`/api/v1/prompts/${versionId}/publish`, {
        method: "POST",
      }),
  },

  // -------------------------------------------------------------------------
  // AI Settings
  // -------------------------------------------------------------------------
  aiSettings: {
    get: () => apiFetch("/api/v1/ai/config"),
    update: (data: unknown) =>
      apiFetch("/api/v1/ai/config", {
        method: "PATCH",
        body: JSON.stringify(data),
      }),
  },

  // -------------------------------------------------------------------------
  // Analytics
  // -------------------------------------------------------------------------
  analytics: {
    overview: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/analytics/overview${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    volume: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/analytics/volume${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    csat: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/analytics/csat${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    agents: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/analytics/agents${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    intents: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/analytics/intents${params ? "?" + new URLSearchParams(params) : ""}`
      ),
  },

  // -------------------------------------------------------------------------
  // Usage
  // -------------------------------------------------------------------------
  usage: {
    tokens: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/usage/tokens${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    cost: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/usage/cost${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    alerts: () => apiFetch("/api/v1/usage/alerts"),
    updateAlerts: (data: unknown) =>
      apiFetch("/api/v1/usage/alerts", {
        method: "PATCH",
        body: JSON.stringify(data),
      }),
  },

  // -------------------------------------------------------------------------
  // Billing
  // -------------------------------------------------------------------------
  billing: {
    summary: () => apiFetch("/api/v1/billing/summary"),
    invoices: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/billing/invoices${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    updatePlan: (data: unknown) =>
      apiFetch("/api/v1/billing/plan", {
        method: "PATCH",
        body: JSON.stringify(data),
      }),
  },

  // -------------------------------------------------------------------------
  // Notifications
  // -------------------------------------------------------------------------
  notifications: {
    list: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/notifications${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    markRead: (id: string) =>
      apiFetch(`/api/v1/notifications/${id}/read`, { method: "POST" }),
    markAllRead: () =>
      apiFetch("/api/v1/notifications/read-all", { method: "POST" }),
    preferences: () => apiFetch("/api/v1/notifications/preferences"),
    updatePreferences: (data: unknown) =>
      apiFetch("/api/v1/notifications/preferences", {
        method: "PATCH",
        body: JSON.stringify(data),
      }),
  },

  // -------------------------------------------------------------------------
  // Logs
  // -------------------------------------------------------------------------
  logs: {
    list: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/logs${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    detail: (id: string) => apiFetch(`/api/v1/logs/${id}`),
  },

  // -------------------------------------------------------------------------
  // WhatsApp Accounts
  // -------------------------------------------------------------------------
  whatsapp: {
    accounts: (params?: Record<string, string>) =>
      apiFetch(
        `/api/v1/whatsapp/accounts${params ? "?" + new URLSearchParams(params) : ""}`
      ),
    createAccount: (data: unknown) =>
      apiFetch("/api/v1/whatsapp/accounts", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    getAccount: (id: string) => apiFetch(`/api/v1/whatsapp/accounts/${id}`),
    deleteAccount: (id: string) =>
      apiFetch(`/api/v1/whatsapp/accounts/${id}`, { method: "DELETE" }),
    createQrSession: (accountId: string, data: unknown) =>
      apiFetch(
        `/api/v1/whatsapp/accounts/${accountId}/qr/sessions?riskAcknowledged=true`,
        {
          method: "POST",
          body: JSON.stringify(data),
        }
      ),
    deleteQrSession: (accountId: string, sessionId: string) =>
      apiFetch(
        `/api/v1/whatsapp/accounts/${accountId}/qr/sessions/${sessionId}`,
        { method: "DELETE" }
      ),
    logout: (id: string) =>
      apiFetch(`/api/v1/whatsapp/accounts/${id}/qr/logout`, {
        method: "POST",
      }),
  },

  // -------------------------------------------------------------------------
  // Admin — System Monitoring
  // -------------------------------------------------------------------------
  admin: {
    systemHealth: () => apiFetch("/api/v1/admin/system/health"),
    systemMetrics: () => apiFetch("/api/v1/admin/system/metrics"),
    tenantHealth: () => apiFetch("/api/v1/admin/system/tenants"),
  },
};
