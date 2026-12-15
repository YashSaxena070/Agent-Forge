"use client";

import clsx from "clsx";
import { useRef, type ReactNode } from "react";

/** Card whose border and surface warm up where the pointer is. */
export function Spotlight({ children, className, hot = false }: { children: ReactNode; className?: string; hot?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  return (
    <div
      ref={ref}
      onPointerMove={(e) => {
        const el = ref.current;
        if (!el) return;
        const r = el.getBoundingClientRect();
        el.style.setProperty("--x", `${e.clientX - r.left}px`);
        el.style.setProperty("--y", `${e.clientY - r.top}px`);
      }}
      className={clsx(
        "group/spot relative overflow-hidden rounded-2xl border bg-steel-850/80 transition duration-300 hover:-translate-y-0.5",
        hot ? "border-ember/40" : "border-steel-700",
        className,
      )}
    >
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-300 group-hover/spot:opacity-100"
        style={{ background: "radial-gradient(380px circle at var(--x) var(--y), rgba(255,138,61,0.12), transparent 45%)" }}
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 rounded-2xl opacity-0 transition-opacity duration-300 group-hover/spot:opacity-100"
        style={{
          padding: 1,
          background: "radial-gradient(260px circle at var(--x) var(--y), rgba(255,194,75,0.7), transparent 50%)",
          WebkitMask: "linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0)",
          WebkitMaskComposite: "xor",
          maskComposite: "exclude",
        }}
      />
      <div className="relative">{children}</div>
    </div>
  );
}
