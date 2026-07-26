import { getRefreshToken, setAuthCookies, clearAuthCookies } from "@/lib/auth/cookies";

const BACKEND_URL =
  process.env.BACKEND_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "";

export async function POST() {
  try {
    const refreshToken = await getRefreshToken();

    if (!refreshToken) {
      return Response.json({ error: "No refresh token" }, { status: 401 });
    }

    const backendResponse = await fetch(`${BACKEND_URL}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });

    if (!backendResponse.ok) {
      // Refresh failed — clear cookies and return 401
      await clearAuthCookies();
      return Response.json(
        { error: "Session expired" },
        { status: 401 }
      );
    }

    const data = await backendResponse.json();
    const { access_token, refresh_token: newRefreshToken } = data as {
      access_token: string;
      refresh_token: string;
    };

    // Rotate both cookies with new tokens
    await setAuthCookies(access_token, newRefreshToken);

    return Response.json({ success: true });
  } catch {
    // If backend is unavailable, clear cookies
    await clearAuthCookies();
    return Response.json(
      { error: "Refresh failed" },
      { status: 401 }
    );
  }
}
