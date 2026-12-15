"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { ExternalLink, Laptop, Monitor, RefreshCw, ShieldCheck, Smartphone, Tablet } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Spinner } from "@/components/ui";
import { ApiError, api } from "@/lib/api";

const DEVICES = [
  { key: "desktop", label: "Desktop", icon: Monitor, width: "100%", height: 640 },
  { key: "laptop", label: "Laptop", icon: Laptop, width: 1024, height: 640 },
  { key: "tablet", label: "Tablet", icon: Tablet, width: 768, height: 720 },
  { key: "mobile", label: "Phone", icon: Smartphone, width: 390, height: 720 },
] as const;

type DeviceKey = (typeof DEVICES)[number]["key"];

/**
 * The generated site, live, before it is deployed. The frame is sandboxed without
 * same-origin rights, so the generated code can never act as the signed-in user.
 */
export function PreviewView({ runId, version }: { runId: string; version: number }) {
  const [src, setSrc] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [device, setDevice] = useState<DeviceKey>("desktop");
  const [loading, setLoading] = useState(true);
  const [nonce, setNonce] = useState(0);

  const open = useCallback(async () => {
    setError(null);
    try {
      const r = await api.engine<{ path: string; expiresAt: string }>(`/api/v1/runs/${runId}/preview`, { method: "POST" });
      setSrc(`/api/proxy/engine${r.path}`);
      setLoading(true);
      setNonce((n) => n + 1);
    } catch (e) {
      setSrc(null);
      setError(e instanceof ApiError || e instanceof Error ? e.message : "The preview could not be opened");
    }
  }, [runId]);

  // new link whenever the files change (fixes, revisions)
  useEffect(() => {
    void open();
  }, [open, version]);

  const current = DEVICES.find((d) => d.key === device)!;

  if (error) {
    return (
      <div className="space-y-4">
        <Alert kind="info">{error}</Alert>
        <Button variant="steel" size="sm" onClick={open}><RefreshCw className="h-3.5 w-3.5" /> Try again</Button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex rounded-xl border border-steel-700 bg-steel-900/70 p-1" role="radiogroup" aria-label="Screen size">
          {DEVICES.map((d) => (
            <button
              key={d.key}
              role="radio"
              aria-checked={device === d.key}
              onClick={() => setDevice(d.key)}
              className={clsx(
                "relative inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-semibold transition-colors",
                device === d.key ? "text-steel-950" : "text-steel-300 hover:text-steel-100",
              )}
            >
              {device === d.key && <motion.span layoutId="device-pill" className="absolute inset-0 rounded-lg bg-molten" transition={{ type: "spring", stiffness: 420, damping: 32 }} />}
              <d.icon className="relative h-3.5 w-3.5" />
              <span className="relative hidden sm:inline">{d.label}</span>
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <span className="hidden items-center gap-1.5 text-xs text-steel-400 md:inline-flex">
            <ShieldCheck className="h-3.5 w-3.5 text-quench" /> Sandboxed preview
          </span>
          <Button variant="ghost" size="sm" onClick={open} aria-label="Reload preview"><RefreshCw className="h-3.5 w-3.5" /> Reload</Button>
          {src && (
            <a href={src} target="_blank" rel="noopener noreferrer">
              <Button variant="steel" size="sm"><ExternalLink className="h-3.5 w-3.5" /> Open</Button>
            </a>
          )}
        </div>
      </div>

      <div className="flex justify-center overflow-hidden rounded-2xl border border-steel-700 bg-[radial-gradient(circle_at_50%_0%,rgba(255,194,75,0.06),transparent_60%)] bg-steel-950/70 p-3 sm:p-5">
        <motion.div
          layout
          transition={{ type: "spring", stiffness: 160, damping: 24 }}
          className={clsx(
            "relative w-full overflow-hidden border border-steel-600 bg-white shadow-[0_30px_80px_-30px_rgba(0,0,0,0.9)]",
            device === "mobile" ? "rounded-[2rem] border-[6px] border-steel-700" : device === "tablet" ? "rounded-[1.4rem] border-[5px] border-steel-700" : "rounded-xl",
          )}
          style={{ maxWidth: current.width }}
        >
          {(device === "desktop" || device === "laptop") && (
            <div className="flex items-center gap-1.5 border-b border-steel-700 bg-steel-850 px-3 py-2">
              {["#e8466b", "#ffc24b", "#5fe3d8"].map((c) => (
                <span key={c} className="h-2.5 w-2.5 rounded-full" style={{ background: c, opacity: 0.8 }} />
              ))}
              <span className="ml-3 truncate rounded-md bg-steel-950/70 px-3 py-0.5 font-mono text-[11px] text-steel-400">preview, not yet deployed</span>
            </div>
          )}
          <AnimatePresence>
            {loading && (
              <motion.div initial={{ opacity: 1 }} exit={{ opacity: 0 }} className="absolute inset-0 z-10 grid place-items-center bg-steel-900">
                <div className="flex flex-col items-center gap-3 text-sm text-steel-300">
                  <Spinner className="h-6 w-6 text-molten" /> Heating up the preview
                </div>
              </motion.div>
            )}
          </AnimatePresence>
          {src && (
            <iframe
              key={`${src}-${nonce}`}
              src={src}
              title="Preview of the generated app"
              sandbox="allow-scripts allow-forms allow-popups allow-modals"
              referrerPolicy="no-referrer"
              loading="lazy"
              onLoad={() => setLoading(false)}
              className="block w-full bg-white"
              style={{ height: current.height }}
            />
          )}
        </motion.div>
      </div>
    </div>
  );
}
