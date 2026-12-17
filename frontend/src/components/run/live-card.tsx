"use client";

import { motion } from "framer-motion";
import { Copy, ExternalLink, Square } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui";
import type { Run } from "@/lib/types";

/** Shown once an app is deployed: arrives molten, cools to quench cyan. */
export function LiveCard({ run, onStop, busy }: { run: Run; onStop: () => void; busy: boolean }) {
  const d = run.deployment!;
  const [copied, setCopied] = useState(false);
  return (
    <motion.section
      initial={{ opacity: 0, scale: 0.96, backgroundColor: "rgba(124,92,255,0.22)", borderColor: "rgba(180,160,255,0.9)" }}
      animate={{ opacity: 1, scale: 1, backgroundColor: "rgba(95,227,216,0.06)", borderColor: "rgba(95,227,216,0.45)" }}
      transition={{ duration: 1.8, ease: "easeOut" }}
      className="relative overflow-hidden rounded-3xl border p-6 sm:p-7"
    >
      <div className="pointer-events-none absolute -right-20 -top-20 h-64 w-64 rounded-full bg-quench/10 blur-3xl" />
      <div className="relative flex flex-wrap items-center justify-between gap-6">
        <div className="min-w-0">
          <div className="flex items-center gap-2 text-sm font-semibold text-quench">
            <span className="relative flex h-2.5 w-2.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-quench opacity-70" />
              <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-quench" />
            </span>
            Live on {d.target_name}
          </div>
          <a href={d.url} target="_blank" rel="noopener noreferrer" className="mt-2 block truncate text-4xl font-medium tracking-[-0.045em] text-steel-100 transition hover:text-quench sm:text-5xl">
            {d.url.replace(/^https?:\/\//, "")}
          </a>
          <p className="mt-1 font-mono text-xs text-steel-400">{d.image}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a href={d.url} target="_blank" rel="noopener noreferrer">
            <Button variant="quench" size="lg"><ExternalLink className="h-4 w-4" /> Open app</Button>
          </a>
          <Button
            variant="steel"
            size="lg"
            onClick={async () => {
              await navigator.clipboard.writeText(d.url);
              setCopied(true);
              setTimeout(() => setCopied(false), 1500);
            }}
          >
            <Copy className="h-4 w-4" /> {copied ? "Copied" : "Copy link"}
          </Button>
          <Button variant="danger" size="lg" onClick={onStop} loading={busy}><Square className="h-3.5 w-3.5" /> Stop</Button>
        </div>
      </div>
    </motion.section>
  );
}
