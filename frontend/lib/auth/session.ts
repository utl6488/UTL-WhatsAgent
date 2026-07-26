import { decodeJwt } from "jose";
import { getAccessToken } from "./cookies";

export interface SessionUser {
  id: string;
  email: string;
  name: string;
  avatar?: string;
}

export interface Session {
  user: SessionUser;
  roles: string[];
  permissions: string[];
  currentCompanyId?: string;
}

/**
 * Reads the access token cookie and decodes the JWT claims.
 * Returns a typed Session or null if no valid token exists.
 * This does NOT verify the signature — that's the backend's job.
 * Server-only: do NOT add "use client" to this file.
 */
export async function getServerSession(): Promise<Session | null> {
  const token = await getAccessToken();

  if (!token) {
    return null;
  }

  try {
    const claims = decodeJwt(token);

    // Extract user info from JWT claims
    const user: SessionUser = {
      id: (claims.sub as string) ?? "",
      email: (claims.email as string) ?? "",
      name: (claims.name as string) ?? "",
      avatar: claims.avatar as string | undefined,
    };

    const roles = (claims.roles as string[]) ?? [];
    const permissions = (claims.permissions as string[]) ?? [];
    const currentCompanyId = claims.companyId as string | undefined;

    return { user, roles, permissions, currentCompanyId };
  } catch {
    // Token is malformed or expired — treat as unauthenticated
    return null;
  }
}
