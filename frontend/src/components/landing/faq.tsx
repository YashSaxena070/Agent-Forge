"use client";

import clsx from "clsx";
import { Plus } from "lucide-react";
import { useId, useState } from "react";

export interface Question {
  q: string;
  a: string;
}

export function Faq({ items }: { items: Question[] }) {
  const [open, setOpen] = useState<number | null>(0);
  const base = useId();
  return (
    <ul className="divide-y divide-white/[0.07] border-y border-white/[0.07]">
      {items.map((item, i) => {
        const isOpen = open === i;
        const id = `${base}-${i}`;
        return (
          <li key={item.q} data-reveal>
            <h3>
              <button
                type="button"
                aria-expanded={isOpen}
                aria-controls={id}
                onClick={() => setOpen(isOpen ? null : i)}
                className="group flex w-full items-center justify-between gap-6 py-6 text-left"
              >
                <span className={clsx("text-lg tracking-[-0.02em] transition-colors sm:text-xl", isOpen ? "text-steel-100" : "text-steel-300 group-hover:text-steel-100")}>{item.q}</span>
                <span
                  className={clsx(
                    "grid h-9 w-9 shrink-0 place-items-center rounded-full border transition-all duration-500",
                    isOpen ? "rotate-45 border-molten/50 bg-spark/15 text-molten" : "border-white/10 text-steel-300 group-hover:border-white/25",
                  )}
                >
                  <Plus className="h-4 w-4" />
                </span>
              </button>
            </h3>
            <div
              id={id}
              role="region"
              className={clsx("grid transition-[grid-template-rows,opacity] duration-500 ease-[cubic-bezier(0.22,1,0.36,1)]", isOpen ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0")}
            >
              <div className="overflow-hidden">
                <p className="max-w-2xl pb-7 text-[15px] leading-relaxed text-steel-400">{item.a}</p>
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
