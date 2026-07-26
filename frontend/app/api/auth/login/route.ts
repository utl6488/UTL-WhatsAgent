import { NextRequest } from "next/server";
import { setAuthCookies } from "@/lib/auth/cookies";

const BACKEND_URL =
  process.env.BACKEND_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const { email, password } = body as { email: string; password: string };

    if (!email || !password) {
      return Response.json(
        { error: "Email and password are required" },
        { status: 400 }
      );
    }

    // Proxy to backend
    const backendResponse = await fetch(`${BACKEND_URL}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });

    const data = await backendResponse.json();

    if (!backendResponse.ok) {
      return Response.json(
        {
          error: data.message || "Authentication failed",
          fieldErrors: data.fieldErrors,
        },
        { status: backendResponse.status }
      );
    }

    // Set httpOnly cookies with tokens
    const { access_token, refresh_token, user } = data as {
      access_token: string;
      refresh_token: string;
      user: Record<string, unknown>;
    };

    await setAuthCookies(access_token, refresh_token);

    // Return user data without tokens
    return Response.json({ user });
  } catch (error) {
    // If backend is unavailable, return a clear error
    const message =
      error instanceof TypeError
        ? "Backend service unavailable"
        : "Internal server error";

    return Response.json({ error: message }, { status: 503 });
  }
}
