"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import { AGENT_ICON, PixelIcon } from "@/components/landing/pixel-icon";
import { AGENTS, CREW } from "@/lib/agents";

/** Rotates through the crew on the sign-in screen. */
export function AuthAside() {
  const [i, setI] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setI((v) => (v + 1) % CREW.length), 2600);
    return () => clearInterval(t);
  }, []);
  const agent = AGENTS[CREW[i]];
  return (
    <div>
      <p className="eyebrow">[ the crew ]</p>
      <h2 className="display mt-4 max-w-md text-5xl xl:text-6xl">
        Your crew is <span className="text-steel-400">standing by</span>
      </h2>
      <div className="mt-10 flex items-center gap-4">
        {CREW.map((id, k) => (
          <motion.span
            key={id}
            animate={{ scale: k === i ? 1.12 : 1, opacity: k === i ? 1 : 0.4 }}
            transition={{ type: "spring", stiffness: 260, damping: 22 }}
            className={clsx("transition-colors duration-500", k === i ? "text-molten drop-shadow-[0_0_10px_rgba(180,160,255,0.7)]" : "text-steel-400")}
          >
            <PixelIcon name={AGENT_ICON[id]} size={30} grid={false} />
          </motion.span>
        ))}
      </div>
      <div className="mt-6 h-16">
        <AnimatePresence mode="wait">
          <motion.p
            key={agent.id}
            initial={{ opacity: 0, y: 10, filter: "blur(6px)" }}
            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
            exit={{ opacity: 0, y: -10, filter: "blur(6px)" }}
            className="max-w-md text-lg text-steel-300"
          >
            <span className="font-medium text-steel-100">{agent.name}</span> {agent.role.charAt(0).toLowerCase() + agent.role.slice(1)}.
          </motion.p>
        </AnimatePresence>
      </div>
    </div>
  );
}
