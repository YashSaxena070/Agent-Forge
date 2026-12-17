"use client";

import { motion } from "framer-motion";
import { FlaskConical, Rocket, ShieldCheck, Stamp } from "lucide-react";
import { ScoreRing } from "@/components/ui";

/** Static preview of the approval screen for the landing page. */
export function ApprovalPreview() {
  return (
    <div className="heat-border rounded-3xl">
      <div className="rounded-3xl bg-steel-850 p-6 sm:p-7">
        <div className="flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-spark/20 text-molten">
            <Stamp className="h-5 w-5" />
          </span>
          <div>
            <div className="text-xl font-medium tracking-[-0.03em]">Leaf &amp; Kettle is ready</div>
            <div className="text-sm text-steel-300">Static site, 6 pages, built in 4 minutes</div>
          </div>
        </div>
        <div className="mt-6 grid grid-cols-[auto_1fr] items-center gap-6">
          <ScoreRing value={8} label="review" size={104} />
          <ul className="space-y-3 text-sm">
            <li className="flex items-center gap-2">
              <FlaskConical className="h-4 w-4 text-quench" />
              <span className="text-steel-100">13 of 13 tests pass</span>
            </li>
            <li className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-quench" />
              <span className="text-steel-100">No blocking security findings</span>
            </li>
            <li>
              <div className="mb-1.5 text-steel-300">Fix rounds used</div>
              <div className="flex gap-1.5">
                {[0, 1, 2].map((i) => (
                  <motion.span
                    key={i}
                    initial={{ scaleX: 0 }}
                    whileInView={{ scaleX: 1 }}
                    viewport={{ once: true }}
                    transition={{ delay: 0.3 + i * 0.15 }}
                    className={`h-2 w-10 origin-left rounded-full ${i === 0 ? "bg-ember" : "bg-white/10"}`}
                  />
                ))}
              </div>
            </li>
          </ul>
        </div>
        <div className="mt-6 flex flex-wrap gap-2">
          <span className="inline-flex h-10 items-center gap-2 rounded-full bg-white px-4 text-sm font-medium text-steel-950 shadow-pill">
            <Rocket className="h-4 w-4" /> Approve and deploy
          </span>
          <span className="inline-flex h-10 items-center rounded-full border border-white/10 bg-white/[0.04] px-4 text-sm font-medium text-steel-100">Request changes</span>
          <span className="inline-flex h-10 items-center rounded-full px-4 text-sm font-medium text-steel-300">Keep the source</span>
        </div>
      </div>
    </div>
  );
}
