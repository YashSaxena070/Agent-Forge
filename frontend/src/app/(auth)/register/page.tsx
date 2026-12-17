"use client";

import clsx from "clsx";
import { motion } from "framer-motion";
import Link from "next/link";
import { useState } from "react";
import { Alert, Button } from "@/components/ui";

function strength(pw: string) {
  let s = 0;
  if (pw.length >= 8) s++;
  if (pw.length >= 12) s++;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) s++;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) s++;
  return s;
}
const STRENGTH = ["Too short", "Weak", "Fair", "Good", "Strong"];

export default function RegisterPage() {
  const [form, setForm] = useState({ fullName: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const score = strength(form.password);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    const res = await fetch("/api/auth/register", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(form),
    });
    const body = await res.json().catch(() => ({}));
    if (res.ok && body.ok) window.location.href = "/apps/new";
    else if (res.ok) window.location.href = "/login";
    else {
      setLoading(false);
      setError(body.message ?? "Registration failed");
    }
  }

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  return (
    <motion.form onSubmit={submit} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
      <div>
        <h1 className="display text-4xl">Light the forge</h1>
        <p className="mt-2 text-steel-300">Create an account. Your first app is a sentence away.</p>
      </div>
      {error && <Alert>{error}</Alert>}
      <div>
        <label className="label" htmlFor="name">Full name</label>
        <input id="name" className="input" required minLength={3} maxLength={100} autoComplete="name" value={form.fullName} onChange={set("fullName")} />
      </div>
      <div>
        <label className="label" htmlFor="email">Email</label>
        <input id="email" className="input" type="email" autoComplete="email" required value={form.email} onChange={set("email")} />
      </div>
      <div>
        <label className="label" htmlFor="password">Password</label>
        <input id="password" className="input" type="password" autoComplete="new-password" required minLength={8} value={form.password} onChange={set("password")} />
        <div className="mt-2 flex items-center gap-3">
          <div className="flex flex-1 gap-1">
            {[0, 1, 2, 3].map((i) => (
              <motion.span
                key={i}
                animate={{ opacity: i < score ? 1 : 0.25 }}
                className={clsx("h-1.5 flex-1 rounded-full", !form.password ? "bg-white/40" : score <= 1 ? "bg-heat" : score === 2 ? "bg-ember" : score === 3 ? "bg-molten" : "bg-quench")}
              />
            ))}
          </div>
          <span className="w-16 text-right text-xs text-steel-300">{form.password ? STRENGTH[score] : "8+ chars"}</span>
        </div>
      </div>
      <Button type="submit" size="lg" className="w-full" loading={loading}>Create account</Button>
      <p className="text-center text-sm text-steel-300">
        Already have an account? <Link href="/login" className="font-semibold text-molten hover:underline">Sign in</Link>
      </p>
    </motion.form>
  );
}
