import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, setSession } from "@/lib/server/session";

export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  let r: Response;
  try {
    r = await fetch(`${BACKEND_URL}/api/v1/auth/login`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "User-Agent": req.headers.get("user-agent") ?? "agentforge-web",
        "X-Forwarded-For": req.headers.get("x-forwarded-for") ?? req.ip ?? "",
      },
      body: JSON.stringify({ email: body.email, password: body.password, mfaCode: body.mfaCode || null }),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({ error: "UNAVAILABLE", message: "Sign-in is unavailable right now. Try again in a moment." }, { status: 502 });
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const res = NextResponse.json(
      { error: data.error ?? "LOGIN_FAILED", message: data.message ?? "Login failed" },
      { status: r.status },
    );
    const retryAfter = r.headers.get("retry-after");
    if (retryAfter) res.headers.set("Retry-After", retryAfter);
    return res;
  }
  const res = NextResponse.json({ ok: true });
  setSession(res, data.data);
  return res;
}
