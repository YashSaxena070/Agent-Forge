import "server-only";
import { cookies } from "next/headers";
import type { NextResponse } from "next/server";

/**
 * Backend-for-frontend session handling. Tokens live in httpOnly cookies so page scripts
 * never see them; the browser only talks to this Next.js server, which attaches them.
 */
export const ACCESS_COOKIE = "af_at";
export const REFRESH_COOKIE = "af_rt";

export const BACKEND_URL = (process.env.BACKEND_URL ?? "http://localhost:8080").replace(/\/$/, "");
export const ENGINE_URL = (process.env.ENGINE_URL ?? "http://localhost:8000").replace(/\/$/, "");

const secure = process.env.COOKIE_SECURE === "true" || process.env.NODE_ENV === "production" && process.env.COOKIE_SECURE !== "false";

export interface TokenPair {
  accessToken: string;
  refreshToken: string;
  expiresIn: number;
}

export function setSession(res: NextResponse, tokens: TokenPair) {
  res.cookies.set(ACCESS_COOKIE, tokens.accessToken, {
    httpOnly: true,
    secure,
    sameSite: "lax",
    path: "/",
    maxAge: Math.max(60, tokens.expiresIn - 30),
  });
  res.cookies.set(REFRESH_COOKIE, tokens.refreshToken, {
    httpOnly: true,
    secure,
    sameSite: "strict",
    path: "/",
    maxAge: 60 * 60 * 24 * 30,
  });
}

export function clearSession(res: NextResponse) {
  res.cookies.set(ACCESS_COOKIE, "", { path: "/", maxAge: 0 });
  res.cookies.set(REFRESH_COOKIE, "", { path: "/", maxAge: 0 });
}

export function readTokens() {
  const jar = cookies();
  return {
    access: jar.get(ACCESS_COOKIE)?.value,
    refresh: jar.get(REFRESH_COOKIE)?.value,
  };
}

// Refresh tokens rotate (single use). Parallel requests from one page must share a single
// refresh call, otherwise the backend sees token reuse and revokes the session.
const inflight = new Map<string, Promise<TokenPair | null>>();

export function refreshTokens(refreshToken: string, userAgent?: string | null): Promise<TokenPair | null> {
  const existing = inflight.get(refreshToken);
  if (existing) return existing;
  const p = doRefresh(refreshToken, userAgent);
  inflight.set(refreshToken, p);
  setTimeout(() => inflight.delete(refreshToken), 30_000);
  return p;
}

async function doRefresh(refreshToken: string, userAgent?: string | null): Promise<TokenPair | null> {
  const r = await fetch(`${BACKEND_URL}/api/v1/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(userAgent ? { "User-Agent": userAgent } : {}) },
    body: JSON.stringify({ refreshToken }),
    cache: "no-store",
  });
  if (!r.ok) return null;
  const body = await r.json();
  return body?.data ?? null;
}
