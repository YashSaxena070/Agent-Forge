"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import { AGENTS, CREW } from "@/lib/agents";

/** Rotates through the crew on the sign-in screen. */
export function AuthAside() {
  const [i, setI] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setI((v) => (v + 1) % CREW.length), 2600);
    return () => clearInterval(t);
  }, []);
  const agent = AGENTS[CREW[i]];
  const Icon = agent.icon;
  return (
    <div>
      <h2 className="display max-w-md text-6xl uppercase xl:text-7xl">Your crew is standing by</h2>
      <div className="mt-10 flex items-center gap-3">
        {CREW.map((id, k) => {
          const A = AGENTS[id].icon;
          return (
            <motion.span
              key={id}
              animate={{ scale: k === i ? 1.15 : 1, opacity: k === i ? 1 : 0.45 }}
              className={`grid h-11 w-11 place-items-center rounded-xl border ${k === i ? "border-molten bg-molten text-steel-950 shadow-glow" : "border-steel-600 bg-steel-850 text-steel-300"}`}
            >
              <A className="h-5 w-5" />
            </motion.span>
          );
        })}
      </div>
      <div className="mt-6 h-16">
        <AnimatePresence mode="wait">
          <motion.p
            key={agent.id}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="max-w-md text-lg text-steel-200"
          >
            <span className="inline-flex items-center gap-2 font-semibold text-molten">
              <Icon className="h-4 w-4" /> {agent.name}
            </span>{" "}
            {agent.role.charAt(0).toLowerCase() + agent.role.slice(1)}.
          </motion.p>
        </AnimatePresence>
      </div>
    </div>
  );
}
