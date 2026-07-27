import { cookies } from "next/headers";

/**
 * GET /api/socket-auth
 * Returns a short-lived token for socket connection.
 * For now, returns the access token as-is (no separate signing key yet).
 */
export async function GET() {
  const cookieStore = await cookies();
  const accessToken = cookieStore.get("access_token");

  if (!accessToken?.value) {
    return Response.json({ error: "Unauthorized" }, { status: 401 });
  }

  return Response.json({ token: accessToken.value });
}
