"use client";

import clsx from "clsx";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect, useRef } from "react";
import { Check, RotateCcw } from "lucide-react";
import { STAGES } from "@/lib/agents";

export type LineState = "running" | "waiting" | "failed" | "done" | "idle";

const SPARKS = [
  { left: 18, delay: 0, size: 3 },
  { left: 72, delay: 0.35, size: 2 },
  { left: 45, delay: 0.7, size: 3 },
  { left: 30, delay: 1.05, size: 2 },
  { left: 60, delay: 0.2, size: 2 },
  { left: 85, delay: 0.9, size: 2 },
  { left: 8, delay: 0.55, size: 2 },
];

/**
 * The forge line: every stage of a release as a station on one track.
 * Finished stations are quenched (cyan), the working station glows molten and throws
 * sparks, and while the developer repairs a rejected build the fix loop arcs back to Code
 * from the gate that rejected it (tests, security, review, or your own feedback).
 */
export function ForgeLine({
  active,
  state,
  fixing = false,
  fixFrom,
  fixLabel = "fixing",
  size = "lg",
  caption,
}: {
  active: number;
  state: LineState;
  fixing?: boolean;
  /** Stage index of the gate that sent the build back (defaults to Test). */
  fixFrom?: number;
  fixLabel?: string;
  size?: "lg" | "md";
  caption?: string;
}) {
  const reduce = useReducedMotion();
  const scroller = useRef<HTMLDivElement>(null);
  const n = STAGES.length;

  // on narrow screens keep the working station in view
  useEffect(() => {
    const el = scroller.current;
    if (!el || el.scrollWidth <= el.clientWidth) return;
    const target = ((Math.max(0, active) + 0.5) / n) * el.scrollWidth - el.clientWidth / 2;
    el.scrollTo({ left: Math.max(0, target), behavior: reduce ? "auto" : "smooth" });
  }, [active, n, reduce]);
  const node = size === "lg" ? 52 : 40;
  const progress = state === "done" ? 1 : Math.max(0, active) / (n - 1);
  const codeIdx = STAGES.findIndex((s) => s.key === "code");
  const fromIdx = Math.max(codeIdx + 1, fixFrom ?? STAGES.findIndex((s) => s.key === "test"));

  return (
    <div ref={scroller} className="scrollbar-thin -mx-2 overflow-x-auto px-2 pb-1 pt-14">
      <div className={clsx("relative", size === "lg" ? "min-w-[680px]" : "min-w-[560px]")}>
        {/* track */}
        <div className="absolute h-[3px] rounded-full bg-white/[0.08]" style={{ top: node / 2 - 1.5, left: `${50 / n}%`, right: `${50 / n}%` }}>
          <motion.div
            className="relative h-full rounded-full"
            style={{ background: "linear-gradient(90deg, #1f8f8a, #5fe3d8 55%, #b4a0ff 82%, #ff8a3d)" }}
            initial={{ width: 0 }}
            animate={{ width: `${progress * 100}%` }}
            transition={reduce ? { duration: 0 } : { type: "spring", stiffness: 60, damping: 18 }}
          >
            {state === "running" && (
              <span className="absolute -right-2 top-1/2 h-4 w-4 -translate-y-1/2 rounded-full bg-molten blur-[6px]" />
            )}
          </motion.div>
        </div>

        {/* fix loop: rejecting gate -> Code */}
        <AnimatePresence>
          {fixing && (
            <motion.div
              key={`loop-${fromIdx}`}
              initial={{ opacity: 0, y: 6, scaleX: 0.6 }}
              animate={{ opacity: 1, y: 0, scaleX: 1 }}
              exit={{ opacity: 0 }}
              transition={{ type: "spring", stiffness: 180, damping: 20 }}
              className="pointer-events-none absolute origin-right"
              style={{ left: `${((codeIdx + 0.5) / n) * 100}%`, width: `${((fromIdx - codeIdx) / n) * 100}%`, top: -30, height: 30 }}
            >
              <svg viewBox="0 0 100 30" preserveAspectRatio="none" className="h-full w-full overflow-visible">
                <path
                  d="M100,30 C100,2 0,2 0,30"
                  fill="none"
                  stroke="#ff8a3d"
                  strokeWidth="2"
                  strokeDasharray="6 6"
                  vectorEffect="non-scaling-stroke"
                  className="animate-dash"
                />
              </svg>
              <span className="absolute left-1/2 top-[-14px] flex -translate-x-1/2 items-center gap-1 whitespace-nowrap rounded-full bg-steel-950 px-2 text-[11px] font-medium text-ember">
                <RotateCcw className="h-3 w-3 animate-spin [animation-direction:reverse] [animation-duration:2s]" /> {fixLabel}
              </span>
            </motion.div>
          )}
        </AnimatePresence>

        <ol className="relative grid" style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}>
          {STAGES.map((stage, i) => {
            const done = state === "done" || i < active;
            const current = !done && i === active;
            const hot = current && state === "running";
            const waiting = current && state === "waiting";
            const failed = current && state === "failed";
            const paused = current && state === "idle";
            const Icon = stage.icon;
            return (
              <li key={stage.key} className="flex flex-col items-center">
                <motion.div
                  initial={reduce ? false : { scale: 0.5, opacity: 0 }}
                  animate={{ scale: hot ? 1.08 : 1, opacity: 1 }}
                  transition={{ delay: reduce ? 0 : i * 0.05, type: "spring", stiffness: 260, damping: 20 }}
                  className="relative"
                  style={{ width: node, height: node }}
                >
                  {hot && (
                    <>
                      <span className="absolute -inset-3 animate-heat-pulse rounded-full bg-ember/30 blur-md" />
                      {!reduce &&
                        SPARKS.map((s, k) => (
                          <span
                            key={k}
                            className="absolute bottom-[70%] animate-rise rounded-full bg-whitehot shadow-[0_0_6px_2px_rgba(180,160,255,0.85)]"
                            style={{ left: `${s.left}%`, width: s.size, height: s.size, animationDelay: `${s.delay}s` }}
                          />
                        ))}
                    </>
                  )}
                  {waiting && <span className="absolute -inset-2 animate-heat-pulse rounded-full border-2 border-molten/70 [animation-duration:2.4s]" />}
                  <div
                    className={clsx(
                      "relative grid h-full w-full place-items-center rounded-full border-2 transition-colors duration-500",
                      done && "border-quench/70 bg-steel-850 text-quench",
                      hot && "border-whitehot/80 bg-molten text-steel-950",
                      waiting && "border-molten bg-steel-850 text-molten",
                      failed && "border-heat bg-heat/20 text-heat",
                      paused && "border-dashed border-steel-300 bg-steel-800 text-steel-200",
                      !done && !current && "border-white/10 bg-steel-900 text-steel-400",
                    )}
                  >
                    <Icon className={size === "lg" ? "h-5 w-5" : "h-4 w-4"} strokeWidth={2.2} />
                    <AnimatePresence>
                      {done && (
                        <motion.span
                          initial={{ scale: 0 }}
                          animate={{ scale: 1 }}
                          exit={{ scale: 0 }}
                          className="absolute -bottom-0.5 -right-0.5 grid h-4 w-4 place-items-center rounded-full bg-quench text-steel-950"
                        >
                          <Check className="h-3 w-3" strokeWidth={3} />
                        </motion.span>
                      )}
                    </AnimatePresence>
                  </div>
                </motion.div>
                <span
                  className={clsx(
                    "mt-2.5 text-center text-[13px] font-medium transition-colors",
                    current ? (failed ? "text-heat" : "text-steel-100") : done ? "text-steel-200" : "text-steel-400",
                  )}
                >
                  {stage.label}
                </span>
                {current && caption && (
                  <motion.span initial={{ opacity: 0 }} animate={{ opacity: 1 }} className={clsx("mt-0.5 text-center text-[11px]", waiting ? "text-molten" : failed ? "text-heat" : paused ? "text-steel-300" : "text-ember")}>
                    {caption}
                  </motion.span>
                )}
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}

/** Compact 9-segment heat bar for app cards. */
export function HeatBar({ active, state }: { active: number; state: LineState }) {
  return (
    <div className="flex gap-1" aria-hidden>
      {STAGES.map((s, i) => {
        const done = state === "done" || i < active;
        const current = !done && i === active;
        return (
          <span
            key={s.key}
            className={clsx(
              "h-1.5 flex-1 rounded-full",
              done && "bg-quench/80",
              current && state === "running" && "animate-shimmer bg-[linear-gradient(90deg,#ff8a3d,#ffe1cc,#ff8a3d)] bg-[length:200%_100%]",
              current && state === "waiting" && "animate-heat-pulse bg-molten",
              current && state === "failed" && "bg-heat",
              !done && !current && "bg-white/[0.08]",
            )}
          />
        );
      })}
    </div>
  );
}
