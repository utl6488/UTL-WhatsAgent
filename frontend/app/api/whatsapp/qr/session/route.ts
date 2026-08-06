import { NextRequest, NextResponse } from "next/server";
import { cookies } from "next/headers";

const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

/**
 * BFF proxy: POST /api/whatsapp/qr/session
 * Forwards to backend POST /api/v1/whatsapp/accounts/{account_id}/qr/sessions
 * Returns { session_id, stream_url }
 */
export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const { account_id, risk_ack_at } = body;

    if (!account_id) {
      return NextResponse.json(
        { error: "account_id is required" },
        { status: 400 }
      );
    }

    const cookieStore = await cookies();
    const sessionToken = cookieStore.get("session_token")?.value;

    const res = await fetch(
      `${BACKEND_URL}/api/v1/whatsapp/accounts/${account_id}/qr/sessions`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(sessionToken
            ? { Authorization: `Bearer ${sessionToken}` }
            : {}),
        },
        body: JSON.stringify({ risk_ack_at }),
      }
    );

    if (!res.ok) {
      const errorData = await res.json().catch(() => ({}));
      return NextResponse.json(
        { error: errorData.message || "Failed to create QR session" },
        { status: res.status }
      );
    }

    const data = await res.json();
    return NextResponse.json(data);
  } catch {
    return NextResponse.json(
      { error: "Internal server error" },
      { status: 500 }
    );
  }
}
