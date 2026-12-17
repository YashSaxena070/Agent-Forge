"use client";

import { useEffect } from "react";
import { gsap, prefersReducedMotion, ScrollTrigger, SplitText } from "./gsap";

/**
 * Wires up the landing page's scroll animations from data attributes, so the sections can stay
 * plain server-rendered markup:
 *   data-split          heading revealed line by line from behind a mask
 *   data-scrub-words    words light up one by one as the paragraph scrolls through
 *   data-reveal         rises in, unblurring (elements entering together are staggered)
 *   data-tilt           panel tilts up into place as it scrolls in
 *   data-parallax="n"   drifts at a different speed than the page
 *   data-count="n"      counts up from zero when it comes into view
 * Mount it after the sections so their own pinned scenes are set up first.
 */
export function ScrollEffects() {
  useEffect(() => {
    if (prefersReducedMotion()) {
      ScrollTrigger.refresh();
      return;
    }
    const ctx = gsap.context(() => {
      gsap.utils.toArray<HTMLElement>("[data-split]").forEach((el) => {
        SplitText.create(el, {
          type: "lines",
          mask: "lines",
          autoSplit: true,
          onSplit: (self) =>
            gsap.from(self.lines, {
              yPercent: 115,
              duration: 1.2,
              stagger: 0.1,
              ease: "expo.out",
              scrollTrigger: { trigger: el, start: "top 88%", once: true },
            }),
        });
      });

      gsap.utils.toArray<HTMLElement>("[data-scrub-words]").forEach((el) => {
        SplitText.create(el, {
          type: "words",
          autoSplit: true,
          onSplit: (self) =>
            gsap.fromTo(
              self.words,
              { opacity: 0.13 },
              { opacity: 1, stagger: 0.1, ease: "none", scrollTrigger: { trigger: el, start: "top 80%", end: "bottom 45%", scrub: true } },
            ),
        });
      });

      gsap.set("[data-reveal]", { opacity: 0 });
      ScrollTrigger.batch("[data-reveal]", {
        start: "top 90%",
        once: true,
        onEnter: (els) =>
          gsap.fromTo(
            els,
            { opacity: 0, y: 48, filter: "blur(8px)" },
            { opacity: 1, y: 0, filter: "blur(0px)", duration: 1.2, stagger: 0.08, ease: "expo.out", overwrite: true, clearProps: "filter" },
          ),
      });

      gsap.utils.toArray<HTMLElement>("[data-tilt]").forEach((el) => {
        gsap.fromTo(
          el,
          { rotateX: 18, y: 90, scale: 0.92, opacity: 0.35 },
          { rotateX: 0, y: 0, scale: 1, opacity: 1, ease: "none", scrollTrigger: { trigger: el, start: "top 98%", end: "top 30%", scrub: 0.6 } },
        );
      });

      gsap.utils.toArray<HTMLElement>("[data-parallax]").forEach((el) => {
        const speed = parseFloat(el.dataset.parallax || "0.15");
        gsap.fromTo(el, { yPercent: speed * 100 }, { yPercent: -speed * 100, ease: "none", scrollTrigger: { trigger: el, start: "top bottom", end: "bottom top", scrub: true } });
      });

      gsap.utils.toArray<HTMLElement>("[data-count]").forEach((el) => {
        const to = parseFloat(el.dataset.count || "0");
        const counter = { v: 0 };
        el.textContent = "0";
        gsap.to(counter, {
          v: to,
          duration: 1.8,
          ease: "expo.out",
          scrollTrigger: { trigger: el, start: "top 92%", once: true },
          onUpdate: () => {
            el.textContent = String(Math.round(counter.v));
          },
        });
      });
    });
    ScrollTrigger.sort();
    ScrollTrigger.refresh();
    return () => ctx.revert();
  }, []);
  return null;
}
