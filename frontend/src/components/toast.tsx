"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";

type Kind = "success" | "error" | "info";

interface Toast {
  id: number;
  kind: Kind;
  title: string;
  body?: string;
}

interface ToastApi {
  success: (title: string, body?: string) => void;
  error: (title: string, body?: string) => void;
  info: (title: string, body?: string) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

const ICON = { success: CheckCircle2, error: AlertTriangle, info: Info };
const STYLE: Record<Kind, string> = {
  success: "border-quench/40 text-quench",
  error: "border-heat/50 text-[#ff9fb4]",
  info: "border-molten/40 text-molten",
};
const LIFETIME_MS = { success: 3800, info: 4500, error: 7000 };

/** Small, stacked, self-dismissing notices for the result of an action. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const next = useRef(1);

  const dismiss = useCallback((id: number) => setToasts((all) => all.filter((t) => t.id !== id)), []);

  const push = useCallback(
    (kind: Kind, title: string, body?: string) => {
      const id = next.current++;
      setToasts((all) => [...all.slice(-3), { id, kind, title, body }]);
      setTimeout(() => dismiss(id), LIFETIME_MS[kind]);
    },
    [dismiss],
  );

  const api = useMemo<ToastApi>(
    () => ({
      success: (t, b) => push("success", t, b),
      error: (t, b) => push("error", t, b),
      info: (t, b) => push("info", t, b),
    }),
    [push],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2">
        <AnimatePresence initial={false}>
          {toasts.map((t) => {
            const Icon = ICON[t.kind];
            return (
              <motion.div
                key={t.id}
                layout
                initial={{ opacity: 0, y: 24, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, x: 60, transition: { duration: 0.18 } }}
                transition={{ type: "spring", stiffness: 380, damping: 30 }}
                role={t.kind === "error" ? "alert" : "status"}
                className={clsx(
                  "pointer-events-auto relative flex gap-3 overflow-hidden rounded-xl border bg-steel-850/95 px-4 py-3 shadow-panel backdrop-blur",
                  STYLE[t.kind],
                )}
              >
                <Icon className="mt-0.5 h-4 w-4 shrink-0" />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-steel-100">{t.title}</p>
                  {t.body && <p className="mt-0.5 text-[13px] text-steel-300">{t.body}</p>}
                </div>
                <button aria-label="Dismiss" onClick={() => dismiss(t.id)} className="-mr-1 h-6 w-6 shrink-0 rounded-md text-steel-400 transition hover:bg-steel-700 hover:text-steel-100">
                  <X className="mx-auto h-3.5 w-3.5" />
                </button>
                <motion.span
                  aria-hidden
                  className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-current opacity-50"
                  initial={{ scaleX: 1 }}
                  animate={{ scaleX: 0 }}
                  transition={{ duration: LIFETIME_MS[t.kind] / 1000, ease: "linear" }}
                />
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside <ToastProvider>");
  return ctx;
}
