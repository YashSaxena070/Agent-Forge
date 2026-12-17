"use client";

import { stackLabel } from "@/lib/status";
import { motion } from "framer-motion";
import { CheckCircle2, Circle } from "lucide-react";
import type { Run } from "@/lib/types";

/** The planner's spec, drawn like a blueprint. */
export function SpecView({ run }: { run: Run }) {
  const spec = run.spec;
  if (!spec) return <p className="text-steel-300">The planner is still writing the spec.</p>;
  const passed = run.testReport?.passed;
  return (
    <div className="space-y-8">
      <p className="max-w-2xl text-lg text-steel-200">{spec.summary}</p>
      <div
        className="rounded-2xl border border-dashed border-[#3c6c9e] p-5"
        style={{
          backgroundColor: "#0e1d33",
          backgroundImage: "linear-gradient(rgba(120,170,230,0.08) 1px, transparent 1px), linear-gradient(90deg, rgba(120,170,230,0.08) 1px, transparent 1px)",
          backgroundSize: "22px 22px",
        }}
      >
        <div className="mb-4 flex items-center justify-between text-sm text-[#9cc3ee]">
          <span className="text-lg font-medium tracking-[-0.02em] text-[#e4ddff]">Pages</span>
          <span>{stackLabel(spec.stack)}</span>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {spec.pages.map((p, i) => (
            <motion.div
              key={p.path}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.06 }}
              className="rounded-xl border border-[#3c6c9e] bg-[#0e1d33]/80 p-4"
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-semibold text-[#e3efff]">{p.name}</span>
                <span className="font-mono text-xs text-[#9cc3ee]">{p.path}</span>
              </div>
              <p className="mt-1 text-sm text-[#b7cfea]">{p.purpose}</p>
            </motion.div>
          ))}
        </div>
      </div>
      <div>
        <h3 className="text-xl font-medium tracking-[-0.03em]">Acceptance criteria</h3>
        <ul className="mt-3 space-y-2">
          {spec.acceptance_criteria.map((c, i) => (
            <motion.li key={c} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.2 + i * 0.05 }} className="flex gap-2.5 text-steel-200">
              {passed ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-quench" /> : <Circle className="mt-0.5 h-4 w-4 shrink-0 text-steel-500" />}
              {c}
            </motion.li>
          ))}
        </ul>
      </div>
    </div>
  );
}
