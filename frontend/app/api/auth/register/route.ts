import { NextRequest } from "next/server";

// Backend register endpoint. Doesn't issue tokens — the user is expected to
// hit /login after signup — so this route deliberately does NOT set cookies.
// (Matches `RegisterForm.tsx` which navigates to `/login?registered=true` on
// success.)

const BACKEND_URL =
  process.env.BACKEND_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "";

interface RegisterPayload {
  name?: string;
  email?: string;
  password?: string;
  companyName?: string;
}

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json()) as RegisterPayload;
    const { name, email, password, companyName } = body;

    if (!email || !password || !companyName) {
      return Response.json(
        { error: "email, password and companyName are required" },
        { status: 400 }
      );
    }

    // Map the form field names to what the backend RegisterRequest expects
    // (see `backend/services/api/app/api/v1/auth/schemas.py:RegisterRequest`).
    // `company_slug` is optional — the backend derives one from company_name
    // when omitted, so we don't send it.
    const backendResponse = await fetch(`${BACKEND_URL}/api/v1/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        company_name: companyName,
        owner_email: email,
        owner_password: password,
        owner_full_name: name || undefined,
      }),
    });

    const data = await backendResponse.json().catch(() => ({}));

    if (!backendResponse.ok) {
      // Surface FastAPI's error envelope: `{ "detail": { "error": { "code", "message", ... } } }`
      // or a plain 422 field-validation payload. Normalise both into
      // `{ error: <string>, fieldErrors?: {...} }` for the form to render.
      const detail = (data as { detail?: unknown }).detail;
      let error = "Registration failed";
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
      return Response.json(
        { error, fieldErrors: (data as { fieldErrors?: unknown }).fieldErrors },
        { status: backendResponse.status }
      );
    }

    // Backend returns { company_id, company_slug, owner_user_id }. Pass it
    // through — the form only checks res.ok, but future code may want the id.
    return Response.json(data);
  } catch (error) {
    const message =
      error instanceof TypeError
        ? "Backend service unavailable"
        : "Internal server error";
    return Response.json({ error: message }, { status: 503 });
  }
}
