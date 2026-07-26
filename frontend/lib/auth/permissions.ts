/**
 * Role hierarchy (lowest → highest):
 * viewer < agent < admin < owner < superadmin
 */

export const ROLE_HIERARCHY = [
  "viewer",
  "agent",
  "admin",
  "owner",
  "superadmin",
] as const;

export type Role = (typeof ROLE_HIERARCHY)[number];

/**
 * Checks if the user has the required role level or above.
 * A user with "admin" role passes a check for "agent" or "viewer".
 */
export function hasRole(userRoles: string[], requiredRole: string): boolean {
  const requiredLevel = ROLE_HIERARCHY.indexOf(requiredRole as Role);
  if (requiredLevel === -1) return false;

  return userRoles.some((role) => {
    const userLevel = ROLE_HIERARCHY.indexOf(role as Role);
    return userLevel >= requiredLevel;
  });
}

/**
 * Direct permission check — user must have the exact permission string.
 */
export function hasPermission(
  userPermissions: string[],
  permission: string
): boolean {
  return userPermissions.includes(permission);
}

/**
 * Known permissions grouped by resource.
 */
export const PERMISSIONS = {
  conversations: {
    view: "conversations:view",
    reply: "conversations:reply",
    handoff: "conversations:handoff",
    assign: "conversations:assign",
    delete: "conversations:delete",
  },
  knowledgeBase: {
    view: "kb:view",
    upload: "kb:upload",
    delete: "kb:delete",
    reindex: "kb:reindex",
  },
  prompts: {
    view: "prompts:view",
    create: "prompts:create",
    edit: "prompts:edit",
    publish: "prompts:publish",
    rollback: "prompts:rollback",
  },
  aiSettings: {
    view: "ai-settings:view",
    edit: "ai-settings:edit",
    test: "ai-settings:test",
  },
  users: {
    view: "users:view",
    invite: "users:invite",
    edit: "users:edit",
    delete: "users:delete",
  },
  roles: {
    view: "roles:view",
    create: "roles:create",
    edit: "roles:edit",
    delete: "roles:delete",
  },
  company: {
    view: "company:view",
    edit: "company:edit",
    delete: "company:delete",
  },
  billing: {
    view: "billing:view",
    manage: "billing:manage",
  },
  analytics: {
    view: "analytics:view",
    export: "analytics:export",
  },
  logs: {
    view: "logs:view",
    export: "logs:export",
  },
  admin: {
    tenants: "admin:tenants",
    system: "admin:system",
    audit: "admin:audit",
  },
} as const;

/** Flattened type for any known permission value */
export type Permission =
  (typeof PERMISSIONS)[keyof typeof PERMISSIONS][keyof (typeof PERMISSIONS)[keyof typeof PERMISSIONS]];
