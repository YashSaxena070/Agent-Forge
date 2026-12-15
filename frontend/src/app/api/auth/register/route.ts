import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, setSession } from "@/lib/server/session";

const UNAVAILABLE = { message: "Registration is unavailable right now. Try again in a moment." };

export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  try {
    const reg = await fetch(`${BACKEND_URL}/api/v1/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fullName: body.fullName, email: body.email, password: body.password }),
      cache: "no-store",
    });
    if (!reg.ok) {
      const data = await reg.json().catch(() => ({}));
      const fields = data.validationErrors ? Object.values(data.validationErrors).join(" ") : "";
      return NextResponse.json({ message: fields || data.message || "Registration failed" }, { status: reg.status >= 500 ? 502 : reg.status });
    }
    const login = await fetch(`${BACKEND_URL}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "User-Agent": req.headers.get("user-agent") ?? "agentforge-web" },
      body: JSON.stringify({ email: body.email, password: body.password }),
      cache: "no-store",
    });
    const data = await login.json().catch(() => ({}));
    if (!login.ok) return NextResponse.json({ message: "Registered, please sign in." }, { status: 200 });
    const res = NextResponse.json({ ok: true });
    setSession(res, data.data);
    return res;
  } catch {
    return NextResponse.json(UNAVAILABLE, { status: 502 });
  }
}
