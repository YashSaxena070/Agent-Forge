"use client";

import type { RunEvent } from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string) {
    super(message);
  }
}

/** Error envelopes from the backend ({message, error, validationErrors}) and the engine ({detail}). */
interface ErrorBody {
  message?: string;
  error?: string;
  validationErrors?: Record<string, string>;
  detail?: string | { msg: string }[];
  data?: unknown;
}

async function request<T>(service: "backend" | "engine", path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("content-type")) headers.set("content-type", "application/json");
  let res: Response;
  try {
    res = await fetch(`/api/proxy/${service}${path}`, { ...init, headers, cache: "no-store" });
  } catch {
    throw new ApiError(0, "You appear to be offline. Check your connection and try again.");
  }
  if (res.status === 401) {
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
    }
    throw new ApiError(401, "Your session expired. Please sign in again.");
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let body: ErrorBody | undefined;
  try {
    body = text ? JSON.parse(text) : undefined;
  } catch {
    // a proxy or crash page instead of JSON
    if (!res.ok) throw new ApiError(res.status, res.status >= 500 ? "The server had a problem. Try again in a moment." : `Request failed (${res.status})`);
    throw new ApiError(res.status, "The server sent an unexpected answer.");
  }
  if (!res.ok) {
    const fields = body?.validationErrors ? Object.values(body.validationErrors).join(" ") : "";
    const detail = Array.isArray(body?.detail)
      ? body.detail.map((d: { msg: string; loc?: unknown[] }) => d.msg).join("; ")
      : body?.detail;
    throw new ApiError(res.status, fields || body?.message || detail || `Request failed (${res.status})`, body?.error);
  }
  // the Spring backend wraps payloads in { success, message, data }
  return (service === "backend" && body && typeof body === "object" && "data" in body ? body.data : body) as T;
}

export const api = {
  backend: <T>(path: string, init?: RequestInit) => request<T>("backend", path, init),
  engine: <T>(path: string, init?: RequestInit) => request<T>("engine", path, init),
  post: (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) }),
};

/** Streams run events over SSE (fetch-based so cookies/proxy auth work). Returns a cancel fn. */
export function streamRunEvents(runId: string, after: number, onEvent: (e: RunEvent) => void, onDone?: () => void) {
  const controller = new AbortController();
  let last = after;

  const connect = async (attempt = 0): Promise<void> => {
    try {
      const res = await fetch(`/api/proxy/engine/api/v1/runs/${runId}/stream?after=${last}`, {
        signal: controller.signal,
        headers: { accept: "text/event-stream" },
        cache: "no-store",
      });
      if (!res.ok || !res.body) throw new Error(`stream ${res.status}`);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split(/\r?\n\r?\n/);
        buffer = parts.pop() ?? "";
        for (const part of parts) {
          let event = "message";
          let data = "";
          for (const line of part.split(/\r?\n/)) {
            if (line.startsWith("event:")) event = line.slice(6).trim();
            else if (line.startsWith("data:")) data += line.slice(5).trim();
          }
          if (event === "run-event" && data) {
            const ev = JSON.parse(data) as RunEvent;
            last = Math.max(last, ev.id);
            onEvent(ev);
          }
        }
      }
      attempt = 0;
    } catch (err) {
      if (controller.signal.aborted) return;
    }
    if (!controller.signal.aborted) {
      await new Promise((r) => setTimeout(r, Math.min(15000, 1000 * 2 ** attempt)));
      if (!controller.signal.aborted) {
        onDone?.();
        return connect(attempt + 1);
      }
    }
  };
  void connect();
  return () => controller.abort();
}
