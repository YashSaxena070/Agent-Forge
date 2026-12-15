"use client";

import { motion, useReducedMotion } from "framer-motion";

/** Headline whose words arrive molten and cool to steel, like freshly forged metal. */
export function CoolingHeadline({ lines, className }: { lines: string[]; className?: string }) {
  const reduce = useReducedMotion();
  let k = 0;
  return (
    <h1 className={className}>
      {lines.map((line, li) => (
        <span key={li} className="block overflow-hidden pb-[0.06em]">
          {line.split(" ").map((word, wi) => {
            const delay = 0.15 + k++ * 0.09;
            return (
              <motion.span
                key={wi}
                className="mr-[0.22em] inline-block"
                initial={reduce ? false : { y: "105%", color: "#fff1c7", textShadow: "0 0 28px rgba(255,138,61,0.9)" }}
                animate={{ y: "0%", color: "#e8ecf5", textShadow: "0 0 0px rgba(255,138,61,0)" }}
                transition={{
                  y: { delay, type: "spring", stiffness: 140, damping: 18 },
                  color: { delay: delay + 0.25, duration: 1.6, ease: "easeOut" },
                  textShadow: { delay: delay + 0.25, duration: 1.8, ease: "easeOut" },
                }}
              >
                {word}
              </motion.span>
            );
          })}
        </span>
      ))}
    </h1>
  );
}
