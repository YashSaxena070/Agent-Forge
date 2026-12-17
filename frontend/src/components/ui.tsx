"use client";

import clsx from "clsx";
import { animate, motion, useInView, useMotionValue, useReducedMotion, useTransform } from "framer-motion";
import { AlertTriangle, CheckCircle2, Info, Loader2 } from "lucide-react";
import { forwardRef, useEffect, useRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import type { Temperature } from "@/lib/status";

type Variant = "molten" | "steel" | "ghost" | "danger" | "quench";

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean; size?: "sm" | "md" | "lg" }
>(function Button({ variant = "molten", loading, size = "md", className, children, ...props }, ref) {
  return (
    <button
      ref={ref}
      {...props}
      disabled={props.disabled || loading}
      className={clsx(
        "group/btn relative inline-flex select-none items-center justify-center gap-2 overflow-hidden rounded-full font-medium tracking-[-0.01em] transition duration-200 active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" && "h-8 px-3.5 text-[13px]",
        size === "md" && "h-10 px-5 text-sm",
        size === "lg" && "h-12 px-7 text-[15px]",
        variant === "molten" && "bg-white text-steel-950 shadow-pill hover:bg-whitehot",
        variant === "quench" && "bg-quench text-steel-950 shadow-quench hover:brightness-110",
        variant === "steel" && "border border-white/10 bg-white/[0.04] text-steel-100 hover:border-white/20 hover:bg-white/[0.08]",
        variant === "ghost" && "text-steel-300 hover:bg-white/[0.06] hover:text-steel-100",
        variant === "danger" && "border border-heat/50 bg-heat/15 text-[#ffb3c4] hover:bg-heat/25",
        className,
      )}
    >
      {(variant === "molten" || variant === "quench") && (
        <span
          aria-hidden
          className="pointer-events-none absolute inset-y-0 -left-1/2 w-1/3 -skew-x-12 bg-spark/30 opacity-0 blur-md transition-all duration-700 group-hover/btn:left-[120%] group-hover/btn:opacity-100"
        />
      )}
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      <span className="relative inline-flex items-center gap-2">{children}</span>
    </button>
  );
});

export function Panel({
  title,
  description,
  action,
  children,
  className,
  bodyClassName,
}: {
  title?: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section className={clsx("panel", className)}>
      {(title || action) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b hairline px-5 py-4">
          <div>
            <h2 className="text-[17px] font-medium tracking-[-0.02em] text-steel-100">{title}</h2>
            {description && <p className="mt-0.5 text-sm text-steel-300">{description}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={clsx("p-5", bodyClassName)}>{children}</div>
    </section>
  );
}

export function Alert({ kind = "error", children }: { kind?: "error" | "info" | "success" | "warning"; children: ReactNode }) {
  const Icon = kind === "success" ? CheckCircle2 : kind === "info" ? Info : AlertTriangle;
  return (
    <motion.div
      initial={{ opacity: 0, y: -6 }}
      animate={{ opacity: 1, y: 0 }}
      role={kind === "error" ? "alert" : "status"}
      className={clsx(
        "flex gap-3 rounded-xl border px-4 py-3 text-sm",
        kind === "error" && "border-heat/40 bg-heat/10 text-[#ffc2cf]",
        kind === "info" && "border-white/10 bg-white/[0.04] text-steel-200",
        kind === "success" && "border-quench/40 bg-quench/10 text-[#bdf5ef]",
        kind === "warning" && "border-ember/40 bg-ember/10 text-[#ffd2a8]",
      )}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0 flex-1">{children}</div>
    </motion.div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={clsx("h-5 w-5 animate-spin text-steel-400", className)} />;
}

export function Empty({ children, icon }: { children: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-white/10 bg-dots px-6 py-14 text-center text-sm text-steel-300">
      {icon}
      {children}
    </div>
  );
}

const TEMP_STYLE: Record<Temperature, string> = {
  cold: "border-white/10 bg-white/[0.04] text-steel-200",
  hot: "border-ember/50 bg-ember/10 text-[#ffd2a8]",
  waiting: "border-molten/60 bg-molten/15 text-molten",
  quenched: "border-quench/50 bg-quench/10 text-quench",
  failed: "border-heat/50 bg-heat/10 text-[#ff9fb4]",
};

export function TempPill({ temp, children }: { temp: Temperature; children: ReactNode }) {
  return (
    <span className={clsx("inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold", TEMP_STYLE[temp])}>
      <span className="relative flex h-1.5 w-1.5">
        {(temp === "hot" || temp === "waiting" || temp === "quenched") && (
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-current opacity-60" />
        )}
        <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-current" />
      </span>
      {children}
    </span>
  );
}

/** Animated number that counts up when it scrolls into view. */
export function CountUp({ value, className, decimals = 0 }: { value: number; className?: string; decimals?: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const reduce = useReducedMotion();
  const mv = useMotionValue(0);
  const text = useTransform(mv, (v) => v.toFixed(decimals));
  useEffect(() => {
    if (!inView) return;
    if (reduce) {
      mv.set(value);
      return;
    }
    const controls = animate(mv, value, { duration: 1.1, ease: [0.22, 1, 0.36, 1] });
    return () => controls.stop();
  }, [inView, value, reduce, mv]);
  return <motion.span ref={ref} className={className}>{text}</motion.span>;
}

/** Circular gauge; fills from cold steel to the given colour. */
export function ScoreRing({ value, max = 10, size = 112, label }: { value: number; max?: number; size?: number; label: string }) {
  const r = size / 2 - 8;
  const c = 2 * Math.PI * r;
  const pct = Math.max(0, Math.min(1, value / max));
  const color = pct >= 0.7 ? "#5fe3d8" : pct >= 0.5 ? "#ff8a3d" : "#f0506e";
  return (
    <div className="relative grid place-items-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#1e1e24" strokeWidth="8" fill="none" />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke={color}
          strokeWidth="8"
          strokeLinecap="round"
          fill="none"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - pct) }}
          transition={{ duration: 1.3, ease: [0.22, 1, 0.36, 1] }}
          style={{ filter: `drop-shadow(0 0 8px ${color}66)` }}
        />
      </svg>
      <div className="absolute text-center">
        <div className="text-4xl font-medium leading-none tracking-[-0.04em]" style={{ color }}>
          <CountUp value={value} />
        </div>
        <div className="mt-1 text-[11px] text-steel-300">{label}</div>
      </div>
    </div>
  );
}
