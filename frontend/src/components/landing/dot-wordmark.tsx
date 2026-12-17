"use client";

import { useEffect, useRef } from "react";
import { prefersReducedMotion } from "./gsap";

interface Dot {
  hx: number;
  hy: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  t: number; // 0..1 along the word, for the colour
}

/** The name, set in dots that scatter away from the cursor and spring back. */
export function DotWordmark({ text = "agentforge" }: { text?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const reduce = prefersReducedMotion();
    let dots: Dot[] = [];
    let w = 0;
    let h = 0;
    let gap = 7;
    let raf = 0;
    let running = false;
    let visible = false;
    const pointer = { x: -9999, y: -9999, active: false };
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    const build = () => {
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      if (!w || !h) return;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      gap = w < 640 ? 4.5 : w < 1100 ? 6 : 7;
      const off = document.createElement("canvas");
      off.width = Math.round(w);
      off.height = Math.round(h);
      const o = off.getContext("2d")!;
      let size = h * 0.92;
      o.font = `500 ${size}px "Geist Variable", system-ui, sans-serif`;
      const measured = o.measureText(text).width * 1.0;
      if (measured > w * 0.98) size *= (w * 0.98) / measured;
      o.font = `500 ${size}px "Geist Variable", system-ui, sans-serif`;
      try {
        (o as CanvasRenderingContext2D & { letterSpacing: string }).letterSpacing = `${-0.05 * size}px`;
      } catch {
        /* older browsers draw without the tighter spacing */
      }
      o.textBaseline = "middle";
      o.textAlign = "center";
      o.fillStyle = "#fff";
      o.fillText(text, w / 2, h * 0.52);
      const img = o.getImageData(0, 0, off.width, off.height).data;
      const next: Dot[] = [];
      for (let y = gap / 2; y < h; y += gap) {
        for (let x = gap / 2; x < w; x += gap) {
          const a = img[(Math.floor(y) * off.width + Math.floor(x)) * 4 + 3];
          if (a > 140) next.push({ hx: x, hy: y, x, y, vx: 0, vy: 0, t: x / w });
        }
      }
      dots = next;
      draw();
    };

    const colour = (t: number, energy: number) => {
      // lavender -> violet -> ember along the word, brighter where the cursor stirs it
      const r = t < 0.6 ? 180 - t * 90 : 126 + (t - 0.6) * 322;
      const g = t < 0.6 ? 160 - t * 110 : 94 + (t - 0.6) * 110;
      const b = t < 0.6 ? 255 : 255 - (t - 0.6) * 495;
      const k = 0.72 + Math.min(0.28, energy);
      return `rgba(${Math.round(r)},${Math.round(g)},${Math.round(b)},${k.toFixed(3)})`;
    };

    const draw = () => {
      ctx.clearRect(0, 0, w, h);
      const r = gap * 0.36;
      // bucket by colour to keep fill calls few
      const buckets = new Map<string, Dot[]>();
      for (const d of dots) {
        const energy = Math.hypot(d.x - d.hx, d.y - d.hy) / 40;
        const key = colour(Math.round(d.t * 24) / 24, Math.round(energy * 6) / 6);
        let list = buckets.get(key);
        if (!list) buckets.set(key, (list = []));
        list.push(d);
      }
      buckets.forEach((list, key) => {
        ctx.fillStyle = key;
        ctx.beginPath();
        for (const d of list) {
          ctx.moveTo(d.x + r, d.y);
          ctx.arc(d.x, d.y, r, 0, Math.PI * 2);
        }
        ctx.fill();
      });
    };

    const step = () => {
      let moving = false;
      const radius = Math.max(70, w * 0.07);
      for (const d of dots) {
        if (pointer.active) {
          const dx = d.x - pointer.x;
          const dy = d.y - pointer.y;
          const dist = Math.hypot(dx, dy);
          if (dist < radius && dist > 0.01) {
            const f = (1 - dist / radius) * 2.6;
            d.vx += (dx / dist) * f;
            d.vy += (dy / dist) * f;
          }
        }
        d.vx += (d.hx - d.x) * 0.06;
        d.vy += (d.hy - d.y) * 0.06;
        d.vx *= 0.82;
        d.vy *= 0.82;
        d.x += d.vx;
        d.y += d.vy;
        if (Math.abs(d.vx) + Math.abs(d.vy) > 0.02 || Math.abs(d.x - d.hx) + Math.abs(d.y - d.hy) > 0.2) moving = true;
      }
      draw();
      if (moving || pointer.active) raf = requestAnimationFrame(step);
      else running = false;
    };

    const kick = () => {
      if (reduce || running || !visible) return;
      running = true;
      raf = requestAnimationFrame(step);
    };

    const onMove = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      pointer.x = e.clientX - rect.left;
      pointer.y = e.clientY - rect.top;
      pointer.active = pointer.x > -40 && pointer.y > -40 && pointer.x < rect.width + 40 && pointer.y < rect.height + 40;
      if (pointer.active) kick();
    };
    const onLeave = () => {
      pointer.active = false;
    };

    const io = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
    });
    io.observe(canvas);
    const ro = new ResizeObserver(() => build());
    ro.observe(canvas);
    document.fonts?.ready.then(build);
    window.addEventListener("pointermove", onMove, { passive: true });
    canvas.addEventListener("pointerleave", onLeave);
    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
      ro.disconnect();
      window.removeEventListener("pointermove", onMove);
      canvas.removeEventListener("pointerleave", onLeave);
    };
  }, [text]);

  return <canvas ref={ref} role="img" aria-label={text} className="block h-[clamp(90px,19vw,290px)] w-full" />;
}
