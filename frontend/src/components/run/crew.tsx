"use client";

import clsx from "clsx";
import { motion } from "framer-motion";
import { Check } from "lucide-react";
import { AGENTS, CREW } from "@/lib/agents";
import type { Run, RunEvent } from "@/lib/types";

type CrewState = "idle" | "working" | "done";

export function crewStates(events: RunEvent[], executing: boolean): Record<string, CrewState> {
  const states: Record<string, CrewState> = {};
  for (const e of events) {
    if (e.type === "agent.started") states[e.agent] = "working";
    else if (e.type === "agent.completed" || e.type === "tests.completed" || e.type === "security.completed" || e.type === "deploy.completed")
      states[e.agent] = "done";
  }
  if (!executing) for (const k of Object.keys(states)) if (states[k] === "working") states[k] = "done";
  return states;
}

export function Crew({ run, events }: { run: Run; events: RunEvent[] }) {
  const states = crewStates(events, !!run.executing || ["planning", "designing", "coding", "testing", "fixing", "securing", "reviewing", "packaging", "deploying", "queued"].includes(run.status));
  const usage = run.usage ?? {};
  const maxTokens = Math.max(1, ...Object.values(usage).map((u) => u.input + u.output));
  return (
    <ul className="space-y-2">
      {CREW.map((id) => {
        const a = AGENTS[id];
        const Icon = a.icon;
        const s = states[id] ?? "idle";
        const u = usage[id];
        const tokens = u ? u.input + u.output : 0;
        return (
          <li key={id} className={clsx("rounded-xl border p-3 transition-colors", s === "working" ? "border-ember/50 bg-ember/5" : "border-steel-700/70 bg-steel-900/40")}>
            <div className="flex items-center gap-3">
              <span
                className={clsx(
                  "relative grid h-9 w-9 shrink-0 place-items-center rounded-xl",
                  s === "working" && "bg-molten text-steel-950",
                  s === "done" && "bg-steel-800 text-quench",
                  s === "idle" && "bg-steel-800 text-steel-400",
                )}
              >
                {s === "working" && <span className="absolute -inset-1 animate-heat-pulse rounded-xl bg-ember/30 blur-sm" />}
                <Icon className="relative h-4 w-4" />
                {s === "done" && (
                  <span className="absolute -bottom-1 -right-1 grid h-4 w-4 place-items-center rounded-full bg-quench text-steel-950">
                    <Check className="h-2.5 w-2.5" strokeWidth={3} />
                  </span>
                )}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold">{a.name}</span>
                  <span className={clsx("text-xs", s === "working" ? "text-ember" : s === "done" ? "text-quench" : "text-steel-500")}>
                    {s === "working" ? "working" : s === "done" ? "done" : "standing by"}
                  </span>
                </div>
                {tokens > 0 && (
                  <div className="mt-1.5 flex items-center gap-2">
                    <div className="h-1 flex-1 overflow-hidden rounded-full bg-steel-700">
                      <motion.div className="h-full rounded-full bg-molten" initial={{ width: 0 }} animate={{ width: `${(tokens / maxTokens) * 100}%` }} transition={{ duration: 1 }} />
                    </div>
                    <span className="text-[11px] tabular-nums text-steel-400">{(tokens / 1000).toFixed(1)}k</span>
                  </div>
                )}
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
