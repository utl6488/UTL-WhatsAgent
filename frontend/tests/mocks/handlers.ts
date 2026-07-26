import { http, HttpResponse } from "msw";

export const handlers = [
  // -------------------------------------------------------------------------
  // Auth
  // -------------------------------------------------------------------------
  http.get("/api/auth/session", () => {
    return HttpResponse.json({
      user: { id: "1", email: "test@example.com", name: "Test User" },
      roles: ["admin"],
      permissions: ["conversations:view", "users:view"],
    });
  }),

  http.post("/api/auth/login", () => {
    return HttpResponse.json({ success: true });
  }),

  http.post("/api/auth/logout", () => {
    return HttpResponse.json({ success: true });
  }),

  http.post("/api/auth/refresh", () => {
    return HttpResponse.json({ success: true });
  }),

  // -------------------------------------------------------------------------
  // Users
  // -------------------------------------------------------------------------
  http.get("/api/v1/users", () => {
    return HttpResponse.json({
      data: [
        { id: "1", email: "admin@example.com", name: "Admin User", role: "admin" },
        { id: "2", email: "agent@example.com", name: "Agent User", role: "agent" },
      ],
      total: 2,
    });
  }),

  // -------------------------------------------------------------------------
  // Conversations
  // -------------------------------------------------------------------------
  http.get("/api/v1/conversations", () => {
    return HttpResponse.json({
      data: [],
      total: 0,
    });
  }),
];
