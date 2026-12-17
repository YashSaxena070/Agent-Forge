"use client";

import clsx from "clsx";
import { useEffect, useRef } from "react";
import { AGENTS, STAGES } from "@/lib/agents";
import { gsap } from "./gsap";
import { PixelIcon, STAGE_ICON } from "./pixel-icon";

const COPY: Record<string, { body: string; output: string }> = {
  plan: { body: "Reads your sentence and writes a spec: the pages, the features and acceptance criteria a test can check.", output: "4 pages, 7 acceptance criteria" },
  design: { body: "Picks the simplest stack that fits, a static site, a Node.js app or a FastAPI app with a database, and plans every file.", output: "static site on nginx, 6 files" },
  code: { body: "Writes real content and code into a vetted template it cannot weaken. Pages are written in parallel.", output: "home, menu, story and contact written" },
  test: { body: "Tests run in a sealed container with no network. Every failure goes back to the developer, up to three rounds.", output: "12 of 13, fixed, 13 of 13 pass" },
  secure: { body: "Static checks for leaked secrets, SQL injection, eval and unsafe browser code. Serious findings block the release.", output: "no blocking findings" },
  review: { body: "A final review scores the release against the spec. A weak score buys one more round of improvements.", output: "scored 8 of 10, approved" },
  package: { body: "A hardened container that runs as a non-root user, plus a CI workflow and a Kubernetes manifest.", output: "non-root container, CI, k8s" },
  approve: { body: "Nothing ships until you look. Deploy it, ask for changes in plain words, or keep the source.", output: "waiting for you" },
  deploy: { body: "Builds on your Docker host, waits for the health check, and brings the old version back if the new one fails.", output: "live at localhost:8104" },
};

export function Pipeline() {
  const root = useRef<HTMLElement>(null);
  const track = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLDivElement>(null);
  const counter = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const mm = gsap.matchMedia();
    mm.add("(min-width: 900px) and (prefers-reduced-motion: no-preference)", () => {
      const t = track.current!;
      const distance = () => Math.max(0, t.scrollWidth - window.innerWidth);
      const tween = gsap.to(t, {
        x: () => -distance(),
        ease: "none",
        scrollTrigger: {
          trigger: root.current,
          start: "top top",
          end: () => `+=${distance()}`,
          pin: true,
          scrub: 0.8,
          invalidateOnRefresh: true,
          onUpdate: (self) => {
            if (bar.current) bar.current.style.transform = `scaleX(${self.progress})`;
            if (counter.current) counter.current.textContent = String(Math.min(STAGES.length, Math.floor(self.progress * STAGES.length) + 1)).padStart(2, "0");
          },
        },
      });
      gsap.utils.toArray<HTMLElement>(".stage-card", t).forEach((card) => {
        gsap.fromTo(
          card,
          { opacity: 0.2, scale: 0.88, rotateY: -14 },
          { opacity: 1, scale: 1, rotateY: 0, ease: "none", scrollTrigger: { trigger: card, containerAnimation: tween, start: "left 100%", end: "left 58%", scrub: true } },
        );
      });
    });
    return () => mm.revert();
  }, []);

  return (
    <section id="how" ref={root} className="relative overflow-hidden border-t hairline bg-steel-950">
      <div aria-hidden className="pointer-events-none absolute inset-0 bg-dots opacity-40 [mask-image:radial-gradient(60%_60%_at_50%_40%,black,transparent)]" />
      <div className="relative flex min-h-[100svh] flex-col justify-center py-24 min-[900px]:py-0">
        <div className="mx-auto flex w-full max-w-7xl items-end justify-between gap-6 px-5 sm:px-8">
          <div>
            <p className="eyebrow">[03] how a release is made</p>
            <h2 data-split className="display mt-4 max-w-3xl text-[clamp(2.1rem,4.4vw,3.9rem)]">
              Nine stations, one track. <span className="text-steel-400">The last gate is you.</span>
            </h2>
          </div>
          <p className="hidden shrink-0 font-mono text-sm text-steel-400 min-[900px]:block">
            <span ref={counter} className="text-steel-100">01</span> / {String(STAGES.length).padStart(2, "0")}
          </p>
        </div>

        <div
          ref={track}
          className="mt-12 flex flex-col gap-4 px-5 [perspective:1400px] sm:px-8 min-[900px]:w-max min-[900px]:flex-row min-[900px]:gap-5 min-[900px]:pl-[max(2rem,calc((100vw-80rem)/2+2rem))] min-[900px]:pr-[12vw]"
        >
          {STAGES.map((s, i) => {
            const agent = AGENTS[s.agent];
            const you = s.key === "approve";
            const copy = COPY[s.key];
            return (
              <article
                key={s.key}
                className={clsx(
                  "stage-card group relative flex w-full flex-col justify-between gap-10 overflow-hidden rounded-3xl border p-7 transition-colors duration-500 min-[900px]:h-[min(58vh,470px)] min-[900px]:w-[370px]",
                  you ? "border-molten/30 bg-gradient-to-b from-spark/[0.14] to-white/[0.01]" : "border-white/[0.08] bg-gradient-to-b from-white/[0.05] to-white/[0.01] hover:border-white/[0.16]",
                )}
              >
                <div className="flex items-start justify-between">
                  <span className={you ? "text-molten" : "text-steel-200 transition-colors duration-500 group-hover:text-molten"}>
                    <PixelIcon name={STAGE_ICON[s.key]} size={64} ripple />
                  </span>
                  <span className="font-mono text-[56px] leading-none tracking-[-0.06em] text-white/[0.07]">{String(i + 1).padStart(2, "0")}</span>
                </div>
                <div>
                  <p className="eyebrow">{agent.name === "You" ? "you" : `${agent.name} agent`}</p>
                  <h3 className="mt-2 text-[28px] font-medium leading-tight tracking-[-0.04em]">{s.label}</h3>
                  <p className="mt-3 text-[15px] leading-relaxed text-steel-300">{copy.body}</p>
                  <p className="mt-6 inline-flex max-w-full items-center gap-2 rounded-full border border-white/10 bg-black/40 px-3 py-1.5 font-mono text-[11.5px] text-steel-300">
                    <span className={clsx("h-1.5 w-1.5 shrink-0 rounded-full", you ? "animate-pulse bg-molten" : "bg-quench")} />
                    <span className="truncate">{copy.output}</span>
                  </p>
                </div>
                <div aria-hidden className="pointer-events-none absolute -bottom-24 -right-16 h-56 w-56 rounded-full bg-spark/0 blur-3xl transition-colors duration-700 group-hover:bg-spark/25" />
              </article>
            );
          })}
        </div>

        <div className="mx-auto mt-12 hidden w-full max-w-7xl px-8 min-[900px]:block">
          <div className="h-px bg-white/10">
            <div ref={bar} className="h-px origin-left scale-x-0 bg-molten" />
          </div>
        </div>
      </div>
    </section>
  );
}
