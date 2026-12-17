"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { Anvil, ExternalLink, Search, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { HeatBar, type LineState } from "@/components/forge-line";
import { Spotlight } from "@/components/spotlight";
import { StatusPill } from "@/components/status-pill";
import { Alert, Button, CountUp } from "@/components/ui";
import { api } from "@/lib/api";
import { stageIndex } from "@/lib/agents";
import { ACTIVE, stackLabel } from "@/lib/status";
import { timeAgo } from "@/lib/time";
import type { Run } from "@/lib/types";
import { useWorkspace } from "@/lib/workspace";

function lineState(r: Run): LineState {
  if (r.status === "deployed" || r.status === "completed") return "done";
  if (r.status === "awaiting_approval") return "waiting";
  if (r.status === "failed" || r.status === "rejected") return "failed";
  if (r.status === "cancelled") return "idle";
  return "running";
}

const FILTERS = [
  { key: "all", label: "All", match: () => true },
  { key: "forge", label: "In the forge", match: (r: Run) => ACTIVE.includes(r.status) },
  { key: "waiting", label: "Waiting for you", match: (r: Run) => r.status === "awaiting_approval" },
  { key: "live", label: "Live", match: (r: Run) => r.status === "deployed" && r.deployment?.status !== "stopped" },
  { key: "stopped", label: "Stopped", match: (r: Run) => ["failed", "rejected", "cancelled"].includes(r.status) },
] as const;

type FilterKey = (typeof FILTERS)[number]["key"];

function Skeleton() {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-52 animate-pulse rounded-2xl border border-steel-700 bg-steel-850/60" />
      ))}
    </div>
  );
}

const IDEAS = [
  "A website for my tea cafe with a menu and opening hours",
  "A booking page for my barber shop",
  "A portfolio for a backend engineer",
];

export default function DashboardPage() {
  const { org, me } = useWorkspace();
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<FilterKey>("all");
  const [query, setQuery] = useState("");

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const all = await api.engine<Run[]>("/api/v1/runs");
        setRuns(all.filter((r) => !r.organizationId || r.organizationId === org?.id));
        if (all.some((r) => ACTIVE.includes(r.status))) timer = setTimeout(load, 4000);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Could not load apps");
      }
    };
    void load();
    return () => clearTimeout(timer);
  }, [org?.id]);

  const visible = useMemo(() => {
    const f = FILTERS.find((x) => x.key === filter)!;
    const q = query.trim().toLowerCase();
    return (runs ?? []).filter((r) => f.match(r) && (!q || `${r.appName ?? ""} ${r.prompt}`.toLowerCase().includes(q)));
  }, [runs, filter, query]);

  const live = runs?.filter((r) => r.status === "deployed" && r.deployment?.status !== "stopped").length ?? 0;
  const working = runs?.filter((r) => ACTIVE.includes(r.status)).length ?? 0;
  const waiting = runs?.filter((r) => r.status === "awaiting_approval").length ?? 0;

  return (
    <div className="space-y-10">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <p className="text-steel-300">Hi {me?.fullName.split(" ")[0] ?? "there"},</p>
          <h1 className="display mt-1 text-5xl">Your apps</h1>
        </div>
        <Link href="/apps/new">
          <Button size="lg"><Sparkles className="h-4 w-4" /> New app</Button>
        </Link>
      </div>

      {runs && runs.length > 0 && (
        <dl className="flex flex-wrap gap-x-12 gap-y-4 border-y hairline py-5">
          {[
            { label: "live", value: live, color: "text-quench" },
            { label: "in the forge", value: working, color: "text-ember" },
            { label: "waiting for you", value: waiting, color: "text-molten" },
          ].map((s) => (
            <div key={s.label} className="flex items-baseline gap-2.5">
              <dd className={`text-5xl font-light leading-none tracking-[-0.05em] ${s.color}`}><CountUp value={s.value} /></dd>
              <dt className="text-steel-300">{s.label}</dt>
            </div>
          ))}
        </dl>
      )}

      {error && <Alert>{error}</Alert>}

      {runs && runs.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Filter apps">
            {FILTERS.map((f) => {
              const count = runs.filter(f.match).length;
              const on = filter === f.key;
              return (
                <button
                  key={f.key}
                  role="radio"
                  aria-checked={on}
                  onClick={() => setFilter(f.key)}
                  className={clsx(
                    "relative rounded-full border px-3.5 py-1.5 text-[13px] font-semibold transition-colors",
                    on ? "border-transparent text-steel-950" : "border-white/10 text-steel-300 hover:border-white/25 hover:text-steel-100",
                  )}
                >
                  {on && <motion.span layoutId="filter-pill" className="absolute inset-0 rounded-full bg-white" transition={{ type: "spring", stiffness: 420, damping: 32 }} />}
                  <span className="relative">
                    {f.label} <span className={clsx("tabular-nums", on ? "text-steel-900/70" : "text-steel-500")}>{count}</span>
                  </span>
                </button>
              );
            })}
          </div>
          <label className="relative w-full max-w-xs">
            <span className="sr-only">Search apps</span>
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-steel-400" />
            <input className="input pl-9 pr-9" placeholder="Search apps" value={query} onChange={(e) => setQuery(e.target.value)} />
            {query && (
              <button aria-label="Clear search" onClick={() => setQuery("")} className="absolute right-2 top-1/2 grid h-6 w-6 -translate-y-1/2 place-items-center rounded-md text-steel-400 hover:bg-steel-700 hover:text-steel-100">
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </label>
        </div>
      )}

      {!runs ? (
        <Skeleton />
      ) : runs.length === 0 ? (
        <motion.div initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} className="panel relative overflow-hidden px-6 py-16 text-center">
          <div className="pointer-events-none absolute inset-x-0 bottom-0 h-1/2 bg-[radial-gradient(50%_80%_at_50%_100%,rgba(124,92,255,0.2),transparent_70%)]" />
          <Anvil className="mx-auto h-12 w-12 text-steel-400" />
          <h2 className="display mt-5 text-4xl">The anvil is cold</h2>
          <p className="mx-auto mt-3 max-w-md text-steel-300">Describe an app in a sentence or two and the crew will plan, build and test it for you.</p>
          <div className="mt-8 flex flex-wrap justify-center gap-2">
            {IDEAS.map((idea) => (
              <Link key={idea} href={`/apps/new?idea=${encodeURIComponent(idea)}`} className="rounded-full border border-white/10 bg-white/[0.02] px-4 py-2 text-sm text-steel-200 transition hover:border-molten/60 hover:text-molten">
                {idea}
              </Link>
            ))}
          </div>
        </motion.div>
      ) : visible.length === 0 ? (
        <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="rounded-2xl border border-dashed border-steel-600 px-6 py-12 text-center text-sm text-steel-300">
          No apps match{query ? ` "${query}"` : " this filter"}.{" "}
          <button className="font-semibold text-molten hover:underline" onClick={() => { setFilter("all"); setQuery(""); }}>Show all</button>
        </motion.p>
      ) : (
        <motion.ul layout className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <AnimatePresence mode="popLayout" initial>
          {visible.map((r, i) => {
            const state = lineState(r);
            return (
              <motion.li
                key={r.id}
                layout
                initial={{ opacity: 0, y: 18, scale: 0.97 }}
                animate={{ opacity: 1, y: 0, scale: 1, transition: { type: "spring", stiffness: 220, damping: 24, delay: Math.min(i, 8) * 0.04 } }}
                exit={{ opacity: 0, scale: 0.94, transition: { duration: 0.15 } }}
              >
                <Link href={`/runs/${r.id}`} className="block h-full">
                  <Spotlight hot={state === "running"} className="h-full">
                    <div className="flex h-full flex-col p-5">
                      <div className="flex items-start justify-between gap-3">
                        <h2 className="text-xl font-medium leading-tight tracking-[-0.03em]">{r.appName ?? "Planning"}</h2>
                        <StatusPill status={r.status} />
                      </div>
                      <p className="mt-2 line-clamp-2 text-sm text-steel-300">{r.prompt}</p>
                      <div className="mt-auto pt-5">
                        <HeatBar active={stageIndex(r.status)} state={state} />
                        <div className="mt-3 flex items-center justify-between text-xs text-steel-400">
                          <span>{timeAgo(r.updatedAt ?? r.createdAt)}{r.stack ? `, ${stackLabel(r.stack)}` : ""}</span>
                          {r.status === "deployed" && r.deployment?.url && r.deployment.status !== "stopped" && (
                            <span className="inline-flex items-center gap-1 font-semibold text-quench">
                              <ExternalLink className="h-3 w-3" /> {r.deployment.url.replace(/^https?:\/\//, "")}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  </Spotlight>
                </Link>
              </motion.li>
            );
          })}
          </AnimatePresence>
        </motion.ul>
      )}
    </div>
  );
}
