import { NextRequest, NextResponse } from "next/server";
import {
  BACKEND_URL,
  ENGINE_URL,
  clearSession,
  readTokens,
  refreshTokens,
  setSession,
  type TokenPair,
} from "@/lib/server/session";

export const dynamic = "force-dynamic";

const UPSTREAMS: Record<string, string> = { backend: BACKEND_URL, engine: ENGINE_URL };
const SERVICE_NAMES: Record<string, string> = { backend: "AgentForge backend", engine: "agent engine" };
const HOP_HEADERS = ["connection", "keep-alive", "transfer-encoding", "content-encoding", "content-length"];
const MAX_BODY_BYTES = 2 * 1024 * 1024;

/** Generated-site previews are authorised by the signed token in their path, never by the session. */
function isPreview(service: string, path: string[]) {
  return service === "engine" && path[0] === "api" && path[1] === "v1" && path[2] === "preview";
}

async function forward(req: NextRequest, base: string, path: string[], token: string | undefined, body: ArrayBuffer | undefined) {
  const trailing = req.nextUrl.pathname.endsWith("/") ? "/" : "";
  const url = new URL(`${base}/${path.map(encodeURIComponent).join("/")}${trailing}`);
  req.nextUrl.searchParams.forEach((v, k) => url.searchParams.append(k, v));
  const headers = new Headers();
  for (const h of ["content-type", "accept", "last-event-id", "user-agent"]) {
    const v = req.headers.get(h);
    if (v) headers.set(h, v);
  }
  if (token) headers.set("authorization", `Bearer ${token}`);
  return fetch(url, { method: req.method, headers, body, cache: "no-store", redirect: "manual", signal: req.signal });
}

function respond(upstream: Response) {
  const headers = new Headers();
  upstream.headers.forEach((v, k) => {
    if (!HOP_HEADERS.includes(k.toLowerCase())) headers.set(k, v);
  });
  return new NextResponse(upstream.body, { status: upstream.status, headers });
}

function unavailable(service: string) {
  return NextResponse.json(
    { success: false, error: "Bad Gateway", message: `The ${SERVICE_NAMES[service]} is not reachable right now. Try again in a moment.` },
    { status: 502 },
  );
}

async function handle(req: NextRequest, { params }: { params: { service: string; path: string[] } }) {
  const base = UPSTREAMS[params.service];
  // Only the public API is forwarded: the internal API is service-to-service, and /metrics,
  // /actuator/* and the API docs stay on the private network (Prometheus reads them directly).
  const publicApi = params.path[0] === "api" && params.path[1] === "v1";
  if (!base || !publicApi || params.path.includes("internal")) return NextResponse.json({ message: "Not found" }, { status: 404 });

  if (isPreview(params.service, params.path)) {
    if (req.method !== "GET" && req.method !== "HEAD") return NextResponse.json({ message: "Method not allowed" }, { status: 405 });
    try {
      return respond(await forward(req, base, params.path, undefined, undefined));
    } catch {
      return unavailable(params.service);
    }
  }

  const declared = Number(req.headers.get("content-length") ?? 0);
  if (declared > MAX_BODY_BYTES) return NextResponse.json({ message: "The request is too large." }, { status: 413 });
  const body = ["GET", "HEAD"].includes(req.method) ? undefined : await req.arrayBuffer();
  if (body && body.byteLength > MAX_BODY_BYTES) return NextResponse.json({ message: "The request is too large." }, { status: 413 });

  let { access, refresh } = readTokens();
  let renewed: TokenPair | null = null;

  try {
    if (!access && refresh) {
      renewed = await refreshTokens(refresh, req.headers.get("user-agent"));
      access = renewed?.accessToken;
    }
    let upstream = await forward(req, base, params.path, access, body);
    if (upstream.status === 401 && refresh && !renewed) {
      renewed = await refreshTokens(refresh, req.headers.get("user-agent"));
      if (renewed) upstream = await forward(req, base, params.path, renewed.accessToken, body);
    }

    const res = respond(upstream);
    if (renewed) setSession(res, renewed);
    else if (upstream.status === 401 && refresh) clearSession(res);
    return res;
  } catch (err) {
    if (req.signal.aborted) return new NextResponse(null, { status: 499 });
    console.error(`proxy ${params.service} ${req.method} failed:`, err instanceof Error ? err.message : err);
    return unavailable(params.service);
  }
}

export { handle as GET, handle as HEAD, handle as POST, handle as PUT, handle as PATCH, handle as DELETE };
