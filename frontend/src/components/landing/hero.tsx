"use client";

import { ArrowRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { gsap, prefersReducedMotion } from "./gsap";
import { HeroRenderer } from "./hero-renderer";
import { PixelIcon, type PixelIconName } from "./pixel-icon";
import { useLenis } from "./smooth-scroll";

const LINES: { text: string; dim?: boolean }[][] = [
  [{ text: "When an idea" }, { text: "reaches out", dim: true }],
  [{ text: "to the crew," }, { text: "software takes shape", dim: true }],
];

const STEPS: { icon: PixelIconName; label: string }[] = [
  { icon: "describe", label: "describe" },
  { icon: "grid", label: "plan" },
  { icon: "build", label: "build" },
  { icon: "loop", label: "test" },
  { icon: "check", label: "ship" },
];

export function Hero() {
  const section = useRef<HTMLElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [webgl, setWebgl] = useState(true);
  const lenis = useLenis();

  useEffect(() => {
    const el = section.current;
    const cv = canvas.current;
    if (!el || !cv) return;
    const reduce = prefersReducedMotion();
    const scene = new HeroRenderer(cv, reduce);
    if (!scene.ok) setWebgl(false);

    const layout = () => {
      scene.setLayout({ coreY: window.innerWidth < 640 ? -0.24 : -0.35 });
      scene.resize();
    };
    layout();
    const resize = new ResizeObserver(layout);
    resize.observe(cv);

    let inView = true;
    const sync = () => (inView && !document.hidden && !reduce ? scene.play() : scene.pause());
    const io = new IntersectionObserver(([entry]) => {
      inView = entry.isIntersecting;
      sync();
    });
    io.observe(cv);
    document.addEventListener("visibilitychange", sync);
    const onPointer = (e: PointerEvent) => scene.setPointer((e.clientX / window.innerWidth) * 2 - 1, -((e.clientY / window.innerHeight) * 2 - 1));
    window.addEventListener("pointermove", onPointer, { passive: true });
    sync();

    const ctx = gsap.context(() => {
      if (reduce) {
        gsap.set(".hero-word, .hero-fade", { opacity: 1, y: 0, filter: "none" });
        return;
      }
      // entrance
      const intro = gsap.timeline({ delay: 0.25 });
      intro
        .fromTo(".hero-word", { yPercent: 70, opacity: 0, filter: "blur(14px)" }, { yPercent: 0, opacity: 1, filter: "blur(0px)", duration: 1.4, stagger: 0.09, ease: "expo.out" })
        .fromTo(".hero-fade", { y: 18, opacity: 0 }, { y: 0, opacity: 1, duration: 1, stagger: 0.12, ease: "expo.out" }, "-=1.0");

      // the scroll story: the hands close in, the spark flares, the dots scatter
      const story = gsap.timeline({
        defaults: { ease: "none" },
        scrollTrigger: {
          trigger: el,
          start: "top top",
          end: "+=160%",
          pin: true,
          scrub: true,
          onUpdate: (self) => scene.setProgress(self.progress),
        },
      });
      story
        .to(".hero-copy", { yPercent: -22, opacity: 0, filter: "blur(12px)", duration: 0.28 }, 0.02)
        .to(".hero-steps", { y: 40, opacity: 0, duration: 0.2 }, 0.02)
        .fromTo(".hero-caption", { opacity: 0, y: 50, filter: "blur(10px)" }, { opacity: 1, y: 0, filter: "blur(0px)", duration: 0.16 }, 0.28)
        .to(".hero-caption", { opacity: 0, y: -50, filter: "blur(10px)", duration: 0.14 }, 0.56)
        .set({}, {}, 1);
    }, el);

    return () => {
      ctx.revert();
      resize.disconnect();
      io.disconnect();
      document.removeEventListener("visibilitychange", sync);
      window.removeEventListener("pointermove", onPointer);
      scene.dispose();
    };
  }, []);

  const seeItInAction = () => {
    const target = document.getElementById("demo");
    if (!target) return;
    if (lenis) lenis.scrollTo(target, { offset: -40, duration: 2.2 });
    else target.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <section ref={section} id="top" className="relative h-[100svh] min-h-[560px] overflow-hidden bg-steel-950">
      <canvas ref={canvas} aria-hidden className="absolute inset-0 h-full w-full" />
      {!webgl && (
        <div aria-hidden className="absolute inset-0 bg-[radial-gradient(40%_40%_at_50%_62%,rgba(124,92,255,0.45),transparent_70%)]" />
      )}
      {/* keep the headline readable where the hands pass behind it */}
      <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-[62%] bg-[radial-gradient(60%_70%_at_50%_30%,rgba(2,2,3,0.72),transparent_75%)] sm:bg-[radial-gradient(48%_60%_at_50%_28%,rgba(2,2,3,0.55),transparent_75%)]" />
      {/* soften the edges into the page */}
      <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-40 bg-gradient-to-t from-steel-950 to-transparent" />

      <div className="hero-copy relative z-10 mx-auto flex max-w-6xl flex-col items-center px-5 pt-[max(7rem,13svh)] text-center">
        <h1 className="text-[clamp(2.2rem,4.5vw,4.3rem)] font-normal leading-[1.04] tracking-[-0.05em]">
          {LINES.map((line, i) => (
            <span key={i} className="block">
              {line.map((part) =>
                part.text.split(" ").map((word, k) => (
                  <span key={`${part.text}-${k}`} className={`hero-word mr-[0.24em] inline-block opacity-0 ${part.dim ? "text-steel-400" : "text-steel-100"}`}>
                    {word}
                  </span>
                )),
              )}
            </span>
          ))}
        </h1>
        <p className="hero-fade mt-6 max-w-xl font-mono text-[12.5px] leading-relaxed text-steel-400 opacity-0 sm:text-[13.5px]">
          one sentence from you, seven ai agents that plan, build and test it,
          <br className="hidden sm:block" /> and nothing goes live until you say so
        </p>
        <div className="hero-fade mt-8 flex flex-wrap items-center justify-center gap-3 opacity-0">
          <button
            type="button"
            onClick={seeItInAction}
            className="group inline-flex h-11 items-center gap-2 rounded-full bg-white px-5 text-sm font-medium text-steel-950 shadow-pill transition hover:bg-whitehot"
          >
            See it in action
            <ArrowRight className="h-4 w-4 transition-transform duration-300 group-hover:translate-x-0.5" />
          </button>
        </div>
      </div>

      <div className="hero-caption pointer-events-none absolute inset-x-0 top-[16svh] z-10 px-5 text-center opacity-0">
        <p className="eyebrow">[ the spark ]</p>
        <p className="mx-auto mt-4 max-w-2xl text-[clamp(1.7rem,3.6vw,3rem)] leading-[1.08] tracking-[-0.045em] text-steel-100">
          Every app starts as one sentence.
          <span className="text-steel-400"> The crew does the rest.</span>
        </p>
      </div>

      <ol className="hero-steps hero-fade absolute inset-x-0 bottom-9 z-10 hidden justify-center gap-10 opacity-0 sm:flex" aria-label="What happens to your idea">
        {STEPS.map((s, i) => (
          <li key={s.label} className="flex flex-col items-center gap-2">
            <span className="text-steel-200 motion-safe:animate-[pixel-cycle_7.5s_ease-in-out_infinite]" style={{ animationDelay: `${(i - STEPS.length) * 1.5}s` }}>
              <PixelIcon name={s.icon} size={26} />
            </span>
            <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-steel-400">{s.label}</span>
          </li>
        ))}
      </ol>

      <noscript>
        <style>{".hero-word,.hero-fade{opacity:1!important}"}</style>
      </noscript>
    </section>
  );
}
