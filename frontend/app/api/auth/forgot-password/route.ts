import { NextRequest } from "next/server";

const BACKEND_URL =
  process.env.BACKEND_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "";

interface ForgotPayload {
  email?: string;
}

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json()) as ForgotPayload;
    const email = body.email?.trim();

    if (!email) {
      return Response.json({ error: "Email is required" }, { status: 400 });
    }

    const backendResponse = await fetch(
      `${BACKEND_URL}/api/v1/auth/forgot-password`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      }
    );

    if (!backendResponse.ok) {
      const data = await backendResponse.json().catch(() => ({}));
      const detail = (data as { detail?: unknown }).detail;
      let error = "Could not send reset link";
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

    // Backend always returns 202 with { status: "accepted" } to avoid account
    // enumeration. Pass through as an opaque success.
    return Response.json({ status: "accepted" });
  } catch (error) {
    const message =
      error instanceof TypeError
        ? "Backend service unavailable"
        : "Internal server error";
    return Response.json({ error: message }, { status: 503 });
  }
}
