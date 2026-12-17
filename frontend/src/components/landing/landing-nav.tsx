"use client";

import clsx from "clsx";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Wordmark } from "@/components/brand";
import { ScrollTrigger } from "./gsap";
import { useLenis } from "./smooth-scroll";

const LINKS = [
  { id: "how", label: "How it works" },
  { id: "crew", label: "The crew" },
  { id: "security", label: "Security" },
  { id: "models", label: "Models" },
  { id: "faq", label: "FAQ" },
];

export function LandingNav() {
  const [active, setActive] = useState<string | null>(null);
  const [hidden, setHidden] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const bar = useRef<HTMLDivElement>(null);
  const lenis = useLenis();

  useEffect(() => {
    const triggers = LINKS.map(({ id }) => {
      const el = document.getElementById(id);
      if (!el) return null;
      return ScrollTrigger.create({
        trigger: el,
        start: "top 55%",
        end: "bottom 55%",
        onToggle: (self) => {
          if (self.isActive) setActive(id);
          else setActive((cur) => (cur === id ? null : cur));
        },
      });
    });
    const page = ScrollTrigger.create({
      start: 0,
      end: "max",
      onUpdate: (self) => {
        setScrolled(self.scroll() > 40);
        setHidden(self.direction === 1 && self.scroll() > 400);
        if (bar.current) bar.current.style.transform = `scaleX(${self.progress})`;
      },
    });
    return () => {
      triggers.forEach((t) => t?.kill());
      page.kill();
    };
  }, []);

  const go = (id: string) => (e: React.MouseEvent) => {
    const el = document.getElementById(id);
    if (!el) return;
    e.preventDefault();
    if (lenis) lenis.scrollTo(el, { offset: -24, duration: 1.8 });
    else el.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <>
      <div ref={bar} aria-hidden className="fixed inset-x-0 top-0 z-[60] h-px origin-left scale-x-0 bg-molten" />
      <header
        className={clsx(
          "fixed inset-x-0 top-0 z-50 transition-[transform,background-color,border-color] duration-500",
          hidden ? "-translate-y-full" : "translate-y-0",
          scrolled ? "border-b border-white/[0.06] bg-steel-950/70 backdrop-blur-xl" : "border-b border-transparent",
        )}
      >
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
          <Wordmark />
          <nav aria-label="Sections" className="hidden rounded-full border border-white/[0.08] bg-white/[0.03] p-1 backdrop-blur-md md:flex">
            {LINKS.map((l) => (
              <a
                key={l.id}
                href={`#${l.id}`}
                onClick={go(l.id)}
                className={clsx(
                  "rounded-full px-3.5 py-1.5 text-[13px] transition-colors duration-300",
                  active === l.id ? "bg-white/[0.09] text-steel-100" : "text-steel-400 hover:text-steel-100",
                )}
              >
                {l.label}
              </a>
            ))}
          </nav>
          <div className="flex items-center gap-1.5">
            <Link href="/login" className="rounded-full px-3.5 py-2 text-[13px] text-steel-300 transition hover:text-steel-100">
              Sign in
            </Link>
            <Link href="/register" className="inline-flex h-9 items-center rounded-full bg-white px-4 text-[13px] font-medium text-steel-950 shadow-pill transition hover:bg-whitehot">
              Get started
            </Link>
          </div>
        </div>
      </header>
    </>
  );
}
