import { NextResponse } from "next/server";
import { BACKEND_URL, clearSession, readTokens } from "@/lib/server/session";

export async function POST() {
  const { refresh } = readTokens();
  if (refresh) {
    await fetch(`${BACKEND_URL}/api/v1/auth/logout`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refreshToken: refresh }),
      cache: "no-store",
    }).catch(() => undefined);
  }
  const res = NextResponse.json({ ok: true });
  clearSession(res);
  return res;
}
