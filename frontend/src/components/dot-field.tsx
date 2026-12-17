"use client";

import clsx from "clsx";
import { useEffect, useRef } from "react";

/**
 * A slowly flowing halftone: a grid of dots whose size follows a drifting wave field, swelling
 * where the pointer is. Decorative; drawn once and left still for reduced motion.
 */
export function DotField({ className, gap = 16, hue = "violet" }: { className?: string; gap?: number; hue?: "violet" | "ember" }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    let w = 0;
    let h = 0;
    let raf = 0;
    let visible = true;
    const start = performance.now();
    const pointer = { x: -9999, y: -9999 };
    const [bright, dim] = hue === "violet" ? ["rgba(196,182,255,0.85)", "rgba(150,128,255,0.38)"] : ["rgba(255,196,160,0.85)", "rgba(255,138,61,0.38)"];

    const resize = () => {
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (reduce) draw(8);
    };

    const draw = (t: number) => {
      ctx.clearRect(0, 0, w, h);
      const maxR = gap * 0.36;
      const big = new Path2D();
      const small = new Path2D();
      for (let y = gap / 2; y < h; y += gap) {
        for (let x = gap / 2; x < w; x += gap) {
          let f = (Math.sin(x * 0.011 + t * 0.55) + Math.sin(y * 0.015 - t * 0.42) + Math.sin((x + y) * 0.007 + t * 0.3) + 3) / 6;
          f = f * f * f;
          const d = Math.hypot(x - pointer.x, y - pointer.y);
          if (d < 180) f = Math.min(1, f + (1 - d / 180) * 0.6);
          const r = Math.max(0.55, f * maxR * 1.6);
          if (r < 0.6) continue;
          const path = f > 0.32 ? big : small;
          path.moveTo(x + r, y);
          path.arc(x, y, Math.min(r, maxR), 0, Math.PI * 2);
        }
      }
      ctx.fillStyle = dim;
      ctx.fill(small);
      ctx.fillStyle = bright;
      ctx.fill(big);
    };

    const tick = () => {
      if (!visible || document.hidden) return;
      draw((performance.now() - start) / 1000);
      raf = requestAnimationFrame(tick);
    };

    const onMove = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      pointer.x = e.clientX - rect.left;
      pointer.y = e.clientY - rect.top;
    };
    const onVis = () => {
      cancelAnimationFrame(raf);
      if (!reduce) raf = requestAnimationFrame(tick);
    };
    const io = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      onVis();
    });

    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    io.observe(canvas);
    window.addEventListener("pointermove", onMove, { passive: true });
    document.addEventListener("visibilitychange", onVis);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
      window.removeEventListener("pointermove", onMove);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, [gap, hue]);

  return <canvas ref={ref} aria-hidden className={clsx("pointer-events-none absolute inset-0 h-full w-full", className)} />;
}
