"use client";

import clsx from "clsx";
import { useEffect, useRef } from "react";
import { gsap, prefersReducedMotion, ScrollTrigger } from "./gsap";

/** An endless row that drifts sideways and speeds up with the scroll. */
export function Marquee({ items, reverse = false, className }: { items: string[]; reverse?: boolean; className?: string }) {
  const row = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = row.current;
    if (!el || prefersReducedMotion()) return;
    const loop = gsap.fromTo(el, { xPercent: reverse ? -50 : 0 }, { xPercent: reverse ? 0 : -50, duration: 46, ease: "none", repeat: -1 });
    const speed = { v: 1 };
    const st = ScrollTrigger.create({
      trigger: el,
      start: "top bottom",
      end: "bottom top",
      onUpdate: (self) => {
        const boost = Math.min(5, 1 + Math.abs(self.getVelocity()) / 260);
        gsap.to(speed, { v: boost, duration: 0.2, overwrite: true, onUpdate: () => void loop.timeScale(speed.v) });
        gsap.to(speed, { v: 1, duration: 1.4, delay: 0.25, ease: "power2.out", onUpdate: () => void loop.timeScale(speed.v) });
      },
    });
    return () => {
      loop.kill();
      st.kill();
    };
  }, [reverse]);

  const content = (hidden: boolean) => (
    <div className="flex shrink-0 items-center" aria-hidden={hidden || undefined}>
      {items.map((item) => (
        <span key={item} className="flex items-center">
          <span className="px-6 sm:px-10">{item}</span>
          <span className="h-2 w-2 rounded-[2px] bg-molten/60 shadow-[0_0_12px_rgba(180,160,255,0.8)]" />
        </span>
      ))}
    </div>
  );

  return (
    <div className={clsx("overflow-hidden [mask-image:linear-gradient(90deg,transparent,black_12%,black_88%,transparent)]", className)}>
      <div ref={row} className="flex w-max">
        {content(false)}
        {content(true)}
      </div>
    </div>
  );
}
