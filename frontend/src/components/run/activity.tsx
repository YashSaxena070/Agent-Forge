"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useRef } from "react";
import { AGENTS } from "@/lib/agents";
import type { RunEvent } from "@/lib/types";

const HIDDEN = new Set(["run.status"]);

function TestBar({ data }: { data: Record<string, unknown> | null }) {
  const report = (data?.report ?? {}) as { total?: number; failed?: number };
  const total = report.total ?? 0;
  const failed = report.failed ?? 0;
  if (!total) return null;
  return (
    <div className="mt-2 flex max-w-xs gap-[3px]">
      {Array.from({ length: Math.min(total, 40) }, (_, i) => (
        <motion.span
          key={i}
          initial={{ scaleY: 0 }}
          animate={{ scaleY: 1 }}
          transition={{ delay: i * 0.025 }}
          className={clsx("h-3 flex-1 origin-bottom rounded-sm", i < total - failed ? "bg-quench/80" : "bg-heat")}
        />
      ))}
    </div>
  );
}

export function Activity({ events, liveFrom }: { events: RunEvent[]; liveFrom: number }) {
  const box = useRef<HTMLDivElement>(null);
  const visible = events.filter((e) => !HIDDEN.has(e.type));

  const primed = useRef(false);
  useEffect(() => {
    const el = box.current;
    if (!el || !visible.length) return;
    if (!primed.current) {
      // first render with history: start at the newest entry
      primed.current = true;
      el.scrollTop = el.scrollHeight;
      return;
    }
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 160;
    if (nearBottom) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [visible.length]);

  if (!visible.length) {
    return (
      <div className="flex items-center gap-3 py-10 text-steel-300">
        <span className="flex gap-1">
          {[0, 1, 2].map((i) => (
            <span key={i} className="h-2 w-2 animate-bounce rounded-full bg-ember" style={{ animationDelay: `${i * 0.15}s` }} />
          ))}
        </span>
        Waking the crew
      </div>
    );
  }

  return (
    <div ref={box} className="scrollbar-thin max-h-[620px] overflow-y-auto pl-4 pr-2">
      <ol className="relative space-y-1 border-l border-steel-700 pl-6">
        <AnimatePresence initial={false}>
          {visible.map((e) => {
            const agent = AGENTS[e.agent] ?? AGENTS.system;
            const Icon = agent.icon;
            const bad = /failed|error/.test(e.type);
            const good = e.type === "deploy.completed" || (e.type === "tests.completed" && /passed/.test(e.message));
            const started = e.type === "agent.started";
            const fresh = e.id > liveFrom;
            return (
              <motion.li
                key={e.id}
                initial={fresh ? { opacity: 0, x: -14, filter: "blur(4px)" } : false}
                animate={{ opacity: 1, x: 0, filter: "blur(0px)" }}
                transition={{ type: "spring", stiffness: 260, damping: 26 }}
                className="relative py-2"
              >
                <span
                  className={clsx(
                    "absolute -left-[37px] top-2 grid h-6 w-6 place-items-center rounded-lg border",
                    bad ? "border-heat/60 bg-heat/15 text-heat" : good ? "border-quench/60 bg-quench/10 text-quench" : e.agent === "user" ? "border-molten/60 bg-molten/15 text-molten" : "border-steel-600 bg-steel-850 text-steel-200",
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                </span>
                <div className="flex items-baseline gap-2">
                  <span className="text-sm font-semibold text-steel-100">{agent.name}</span>
                  <time className="text-xs text-steel-500">
                    {new Date(e.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
                  </time>
                </div>
                <p
                  className={clsx(
                    "whitespace-pre-wrap break-words text-sm",
                    bad && "text-[#ff9fb4]",
                    good && "font-semibold text-quench",
                    started && "text-steel-400",
                    !bad && !good && !started && "text-steel-200",
                    e.type === "deploy.progress" && "font-mono text-[12.5px] text-steel-300",
                  )}
                >
                  {e.message}
                </p>
                {e.type === "tests.completed" && <TestBar data={e.data} />}
              </motion.li>
            );
          })}
        </AnimatePresence>
      </ol>
    </div>
  );
}
