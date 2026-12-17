"use client";

import clsx from "clsx";
import { motion } from "framer-motion";
import { CheckCircle2, ChevronDown, FlaskConical, ShieldAlert, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { CountUp, ScoreRing } from "@/components/ui";
import { AGENTS } from "@/lib/agents";
import type { Run } from "@/lib/types";

export function QualityView({ run }: { run: Run }) {
  const t = run.testReport;
  const findings = run.securityReport?.findings ?? [];
  const [showOutput, setShowOutput] = useState(false);
  const usage = Object.entries(run.usage ?? {});
  const total = usage.reduce((n, [, u]) => n + u.input + u.output, 0);
  const calls = usage.reduce((n, [, u]) => n + u.calls, 0);
  const metric = (u: { input: number; output: number; calls: number }) => (total ? u.input + u.output : u.calls);
  usage.sort((a, b) => metric(b[1]) - metric(a[1]));
  const max = Math.max(1, ...usage.map(([, u]) => metric(u)));

  return (
    <div className="space-y-10">
      <div className="grid gap-8 md:grid-cols-[auto_1fr]">
        {run.review ? <ScoreRing value={run.review.score} label="review score" size={132} /> : <div className="grid h-[132px] w-[132px] place-items-center rounded-full border-4 border-steel-700 text-sm text-steel-400">no review yet</div>}
        <div>
          <div className="flex items-center gap-2">
            <FlaskConical className="h-5 w-5 text-molten" />
            <h3 className="text-xl font-medium tracking-[-0.03em]">Tests</h3>
          </div>
          {t ? (
            <>
              <p className="mt-2 text-steel-200">
                <span className={clsx("text-4xl font-light tracking-[-0.04em]", t.passed ? "text-quench" : "text-heat")}>
                  <CountUp value={t.total - t.failed} />
                </span>
                <span className="text-steel-400"> of {t.total} passing, in a {t.runner} sandbox, {t.duration_seconds}s</span>
              </p>
              <div className="mt-3 flex gap-[3px]">
                {Array.from({ length: Math.min(t.total, 60) }, (_, i) => (
                  <motion.span key={i} initial={{ scaleY: 0 }} animate={{ scaleY: 1 }} transition={{ delay: i * 0.02 }} className={clsx("h-6 flex-1 origin-bottom rounded", i < t.total - t.failed ? "bg-quench/80" : "bg-heat")} />
                ))}
              </div>
              <button onClick={() => setShowOutput(!showOutput)} className="mt-3 flex items-center gap-1 text-sm text-steel-300 hover:text-steel-100">
                <ChevronDown className={clsx("h-4 w-4 transition", showOutput && "rotate-180")} /> {showOutput ? "Hide" : "Show"} test output
              </button>
              {showOutput && (
                <motion.pre initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} className="code scrollbar-thin mt-2 max-h-80 overflow-auto rounded-xl border border-steel-700 bg-steel-950 p-4 text-steel-200">
                  {t.output}
                </motion.pre>
              )}
            </>
          ) : (
            <p className="mt-2 text-steel-400">Tests haven't run yet.</p>
          )}
        </div>
      </div>

      <section>
        <div className="flex items-center gap-2">
          {findings.some((f) => f.severity === "high") ? <ShieldAlert className="h-5 w-5 text-heat" /> : <ShieldCheck className="h-5 w-5 text-quench" />}
          <h3 className="text-xl font-medium tracking-[-0.03em]">Security scan</h3>
        </div>
        {!run.securityReport ? (
          <p className="mt-2 text-steel-400">The scan hasn't run yet.</p>
        ) : findings.length === 0 ? (
          <p className="mt-2 flex items-center gap-2 text-quench"><CheckCircle2 className="h-4 w-4" /> No findings.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {findings.map((f, i) => (
              <motion.li
                key={i}
                initial={{ opacity: 0, x: -8 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.04 }}
                className={clsx("rounded-r-xl border-l-4 bg-steel-900/60 px-4 py-2.5 text-sm", f.severity === "high" ? "border-heat" : f.severity === "medium" ? "border-molten" : "border-steel-500")}
              >
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className={clsx("font-semibold capitalize", f.severity === "high" ? "text-heat" : f.severity === "medium" ? "text-molten" : "text-steel-300")}>{f.severity}</span>
                  <span className="font-mono text-xs text-steel-400">{f.file}:{f.line}</span>
                </div>
                <p className="mt-0.5 text-steel-200">{f.message}</p>
              </motion.li>
            ))}
          </ul>
        )}
      </section>

      {run.review && (run.review.strengths.length > 0 || run.review.issues.length > 0) && (
        <section className="grid gap-6 md:grid-cols-2">
          <div>
            <h3 className="text-xl font-medium tracking-[-0.03em]">What the reviewer liked</h3>
            <ul className="mt-3 space-y-2 text-sm text-steel-200">
              {run.review.strengths.map((s) => <li key={s} className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-quench" />{s}</li>)}
            </ul>
          </div>
          {run.review.issues.length > 0 && (
            <div>
              <h3 className="text-xl font-medium tracking-[-0.03em]">Worth improving</h3>
              <ul className="mt-3 space-y-2 text-sm text-steel-200">
                {run.review.issues.map((s) => <li key={s} className="border-l-2 border-molten pl-3">{s}</li>)}
              </ul>
            </div>
          )}
        </section>
      )}

      {usage.length > 0 && (
        <section>
          <h3 className="text-xl font-medium tracking-[-0.03em]">
            {total ? (
              <>Model usage: <CountUp value={total / 1000} decimals={1} />k tokens</>
            ) : (
              <>Model usage: <CountUp value={calls} /> calls</>
            )}
          </h3>
          <ul className="mt-4 space-y-2.5">
            {usage.map(([agent, u], i) => (
              <li key={agent} className="grid grid-cols-[100px_1fr_90px] items-center gap-3 text-sm">
                <span className="text-steel-200">{AGENTS[agent]?.name ?? agent}</span>
                <div className="h-2.5 overflow-hidden rounded-full bg-steel-800">
                  <motion.div className="h-full rounded-full bg-molten" initial={{ width: 0 }} animate={{ width: `${(metric(u) / max) * 100}%` }} transition={{ delay: i * 0.08, duration: 0.9, ease: [0.22, 1, 0.36, 1] }} />
                </div>
                <span className="text-right tabular-nums text-steel-400">{u.calls} calls</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
