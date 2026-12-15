"use client";

import { AnimatePresence, motion } from "framer-motion";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { OtpInput } from "@/components/otp-input";
import { Alert, Button } from "@/components/ui";

function LoginForm() {
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [useBackup, setUseBackup] = useState(false);
  const [needsMfa, setNeedsMfa] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [shake, setShake] = useState(0);

  async function submit(e?: React.FormEvent) {
    e?.preventDefault();
    setLoading(true);
    setError(null);
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ email, password, mfaCode: needsMfa ? mfaCode : undefined }),
    });
    const body = await res.json().catch(() => ({}));
    if (res.ok) {
      const next = params.get("next");
      window.location.href = next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard";
      return;
    }
    setLoading(false);
    if (body.error === "MFA_REQUIRED") {
      setNeedsMfa(true);
      return;
    }
    setShake((s) => s + 1);
    setMfaCode("");
    setError(body.message ?? "Sign-in failed. Check your email and password.");
  }

  return (
    <motion.div key={shake} animate={shake ? { x: [0, -10, 10, -6, 6, 0] } : {}} transition={{ duration: 0.4 }}>
      <AnimatePresence mode="wait">
        {!needsMfa ? (
          <motion.form key="pw" onSubmit={submit} initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }} className="space-y-5">
            <div>
              <h1 className="display text-5xl uppercase">Welcome back</h1>
              <p className="mt-2 text-steel-300">Sign in to see what your crew has built.</p>
            </div>
            {error && <Alert>{error}</Alert>}
            <div>
              <label className="label" htmlFor="email">Email</label>
              <input id="email" className="input" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <label className="label" htmlFor="password">Password</label>
              <input id="password" className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <Button type="submit" size="lg" className="w-full" loading={loading}>Sign in</Button>
            <p className="text-center text-sm text-steel-300">
              New to AgentForge?{" "}
              <Link href="/register" className="font-semibold text-molten hover:underline">Create an account</Link>
            </p>
          </motion.form>
        ) : (
          <motion.form key="mfa" onSubmit={submit} initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }} className="space-y-6">
            <div>
              <h1 className="display text-5xl uppercase">Two-step check</h1>
              <p className="mt-2 text-steel-300">
                {useBackup ? "Enter one of your 10-character backup codes." : "Enter the 6-digit code from your authenticator app."}
              </p>
            </div>
            {error && <Alert>{error}</Alert>}
            {useBackup ? (
              <input className="input text-center font-mono text-lg tracking-[0.3em]" autoFocus maxLength={12} value={mfaCode} onChange={(e) => setMfaCode(e.target.value.toUpperCase())} aria-label="Backup code" />
            ) : (
              <OtpInput value={mfaCode} onChange={setMfaCode} autoFocus />
            )}
            <Button type="submit" size="lg" className="w-full" loading={loading} disabled={useBackup ? mfaCode.length < 10 : mfaCode.length < 6}>
              Verify and sign in
            </Button>
            <button type="button" onClick={() => { setUseBackup(!useBackup); setMfaCode(""); }} className="w-full text-center text-sm text-steel-300 hover:text-steel-100">
              {useBackup ? "Use my authenticator app instead" : "I don't have my phone: use a backup code"}
            </button>
          </motion.form>
        )}
      </AnimatePresence>
    </motion.div>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
