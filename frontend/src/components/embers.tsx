"use client";

import { useReducedMotion } from "framer-motion";
import { useEffect, useRef } from "react";

/** One-shot burst of sparks, e.g. when an app goes live. */
export function SparkBurst({ fire }: { fire: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const reduce = useReducedMotion();
  useEffect(() => {
    if (!fire || reduce) return;
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const parts = Array.from({ length: 140 }, () => {
      const a = Math.random() * Math.PI * 2;
      const s = 2 + Math.random() * 7;
      return { x: w / 2, y: h * 0.45, vx: Math.cos(a) * s, vy: Math.sin(a) * s - 2, life: 0, max: 50 + Math.random() * 50, cool: Math.random() < 0.4 };
    });
    let raf = 0;
    const tick = () => {
      ctx.clearRect(0, 0, w, h);
      ctx.globalCompositeOperation = "lighter";
      let alive = 0;
      for (const p of parts) {
        if (p.life > p.max) continue;
        alive++;
        p.life++;
        p.vy += 0.12;
        p.vx *= 0.985;
        p.x += p.vx;
        p.y += p.vy;
        const a = 1 - p.life / p.max;
        ctx.strokeStyle = p.cool ? `rgba(95,227,216,${a})` : Math.random() < 0.5 ? `rgba(${160 + Math.random() * 60},${130 + Math.random() * 50},255,${a})` : `rgba(255,${130 + Math.random() * 60},70,${a})`;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(p.x, p.y);
        ctx.lineTo(p.x - p.vx * 2.2, p.y - p.vy * 2.2);
        ctx.stroke();
      }
      if (alive) raf = requestAnimationFrame(tick);
      else ctx.clearRect(0, 0, w, h);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [fire, reduce]);
  return <canvas ref={ref} aria-hidden className="pointer-events-none fixed inset-0 z-50 h-full w-full" />;
}
