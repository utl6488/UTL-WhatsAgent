import { NextRequest } from "next/server";

const BACKEND_URL =
  process.env.BACKEND_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "";

interface ResetPayload {
  token?: string;
  password?: string;
}

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json()) as ResetPayload;
    const { token, password } = body;

    if (!token || !password) {
      return Response.json(
        { error: "Token and password are required" },
        { status: 400 }
      );
    }

    const backendResponse = await fetch(
      `${BACKEND_URL}/api/v1/auth/reset-password`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, password }),
      }
    );

    if (!backendResponse.ok) {
      const data = await backendResponse.json().catch(() => ({}));
      const detail = (data as { detail?: unknown }).detail;
      let error = "Reset failed";
      if (typeof detail === "string") {
        error = detail;
      } else if (
        detail &&
        typeof detail === "object" &&
        "error" in detail &&
        detail.error &&
        typeof detail.error === "object" &&
        "message" in detail.error &&
        typeof (detail.error as { message: unknown }).message === "string"
      ) {
        error = (detail.error as { message: string }).message;
      }
      return Response.json({ error }, { status: backendResponse.status });
    }

    // Backend returns 204 on success. Turn that into a JSON success for the form.
    return Response.json({ status: "ok" });
  } catch (error) {
    const message =
      error instanceof TypeError
        ? "Backend service unavailable"
        : "Internal server error";
    return Response.json({ error: message }, { status: 503 });
  }
}
