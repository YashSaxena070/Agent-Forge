"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { FlaskConical, HardDrive, MessageSquareText, PackageOpen, Plug, Rocket, Server, ShieldCheck, Stamp, XCircle } from "lucide-react";
import Link from "next/link";
import { forwardRef, useEffect, useState } from "react";
import { Alert, Button, ScoreRing } from "@/components/ui";
import { api } from "@/lib/api";
import type { DeployTarget, Run, SystemInfo } from "@/lib/types";

type Mode = "deploy" | "revise";

type ApprovalProps = { run: Run; deployError?: string | null; onDone: () => void };

// forwardRef: the run page shows this inside AnimatePresence mode="popLayout", which measures its child through a ref.
export const ApprovalPanel = forwardRef<HTMLElement, ApprovalProps>(function ApprovalPanel({ run, deployError, onDone }, ref) {
  const [targets, setTargets] = useState<DeployTarget[]>([]);
  const [info, setInfo] = useState<SystemInfo | null>(null);
  const [targetId, setTargetId] = useState<string>("local");
  const [port, setPort] = useState("");
  const [feedback, setFeedback] = useState("");
  const [mode, setMode] = useState<Mode>("deploy");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [check, setCheck] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    if (run.organizationId) {
      api.backend<DeployTarget[]>(`/api/v1/organizations/${run.organizationId}/deploy-targets`).then(setTargets).catch(() => setTargets([]));
    }
    api.engine<SystemInfo>("/api/v1/system/info").then((i) => {
      setInfo(i);
      if (!i.allowLocalDeploy) setTargetId("");
    }).catch(() => undefined);
  }, [run.organizationId]);

  async function decide(action: "deploy" | "revise" | "finish" | "reject") {
    setBusy(action);
    setError(null);
    try {
      await api.engine(`/api/v1/runs/${run.id}/decision`, api.post({
        action,
        targetId: action === "deploy" ? targetId : undefined,
        hostPort: action === "deploy" && port ? Number(port) : undefined,
        feedback: action === "revise" ? feedback : undefined,
      }));
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    } finally {
      setBusy(null);
    }
  }

  async function testConnection() {
    setCheck({ ok: true, text: "Connecting..." });
    try {
      const r = await api.engine<{ ok: boolean; error?: string; server_version?: string; os?: string }>("/api/v1/deploy-targets/check", api.post({ targetId, organizationId: run.organizationId }));
      setCheck(r.ok ? { ok: true, text: `Connected to Docker ${r.server_version} on ${r.os}` } : { ok: false, text: r.error ?? "Connection failed" });
    } catch (e) {
      setCheck({ ok: false, text: e instanceof Error ? e.message : String(e) });
    }
  }

  const t = run.testReport;
  const findings = run.securityReport?.findings ?? [];
  const blocking = findings.filter((f) => f.severity === "high").length;
  const options = [
    ...(info?.allowLocalDeploy !== false ? [{ id: "local", name: "This machine", detail: "Local Docker", icon: HardDrive }] : []),
    ...targets.map((tg) => ({ id: tg.id, name: tg.name, detail: tg.dockerHost.replace("tcp://", ""), icon: Server })),
  ];

  return (
    <motion.section
      ref={ref}
      initial={{ opacity: 0, y: 24, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: "spring", stiffness: 160, damping: 20 }}
      className="heat-border rounded-3xl"
    >
      <div className="rounded-3xl bg-steel-850 p-6 sm:p-7">
        <div className="flex flex-wrap items-center gap-4">
          <motion.span
            initial={{ rotate: -25, scale: 0.4 }}
            animate={{ rotate: 0, scale: 1 }}
            transition={{ type: "spring", stiffness: 300, damping: 12, delay: 0.2 }}
            className="grid h-12 w-12 place-items-center rounded-2xl bg-molten text-steel-950 shadow-glow"
          >
            <Stamp className="h-6 w-6" />
          </motion.span>
          <div>
            <h2 className="display text-3xl">Your turn</h2>
            <p className="text-steel-300">The release passed every gate. Look it over, then decide what happens next.</p>
          </div>
        </div>

        <div className="mt-6 grid gap-6 border-y hairline py-6 sm:grid-cols-[auto_1fr]">
          {run.review && <ScoreRing value={run.review.score} label="review" size={104} />}
          <ul className="grid content-center gap-3 text-sm sm:grid-cols-2">
            <li className="flex items-center gap-2.5">
              <FlaskConical className="h-4 w-4 text-quench" />
              {t ? <span><b className="text-steel-100">{t.total - t.failed} of {t.total}</b> <span className="text-steel-300">tests pass</span></span> : "Tests not run"}
            </li>
            <li className="flex items-center gap-2.5">
              <ShieldCheck className="h-4 w-4 text-quench" />
              {findings.length === 0 ? (
                <span className="text-steel-100">No security findings</span>
              ) : (
                <span><b className="text-steel-100">{findings.length} security {findings.length === 1 ? "note" : "notes"}</b><span className="text-steel-300">{blocking ? `, ${blocking} blocking` : ", none blocking"}</span></span>
              )}
            </li>
            <li className="flex items-center gap-2.5 sm:col-span-2 text-steel-300">
              Check the Files tab for the code and the Quality tab for details.
            </li>
          </ul>
        </div>

        {deployError && <div className="mt-5"><Alert>The last deployment failed: {deployError}</Alert></div>}
        {error && <div className="mt-5"><Alert>{error}</Alert></div>}

        <div className="mt-6 flex gap-1 rounded-xl bg-steel-900 p-1 sm:inline-flex" role="tablist">
          {([["deploy", "Deploy", Rocket], ["revise", "Request changes", MessageSquareText]] as const).map(([m, label, Icon]) => (
            <button key={m} role="tab" aria-selected={mode === m} onClick={() => setMode(m)} className={clsx("relative flex flex-1 items-center justify-center gap-2 whitespace-nowrap rounded-lg px-4 py-2 text-sm font-semibold transition-colors", mode === m ? "text-steel-100" : "text-steel-400 hover:text-steel-200")}>
              {mode === m && <motion.span layoutId="approval-tab" className="absolute inset-0 rounded-lg bg-steel-700" transition={{ type: "spring", stiffness: 400, damping: 34 }} />}
              <Icon className="relative h-4 w-4" /> <span className="relative">{label}</span>
            </button>
          ))}
        </div>

        <AnimatePresence mode="wait">
          {mode === "deploy" ? (
            <motion.div key="deploy" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} className="mt-5 space-y-5">
              <fieldset>
                <legend className="label">Where should it run?</legend>
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {options.map((o) => (
                    <button
                      key={o.id}
                      type="button"
                      onClick={() => { setTargetId(o.id); setCheck(null); }}
                      className={clsx("relative flex items-center gap-3 rounded-xl border p-3 text-left transition", targetId === o.id ? "border-molten bg-molten/10" : "border-steel-600 hover:border-steel-400")}
                    >
                      <o.icon className={clsx("h-5 w-5", targetId === o.id ? "text-molten" : "text-steel-400")} />
                      <span className="min-w-0">
                        <span className="block truncate text-sm font-semibold">{o.name}</span>
                        <span className="block truncate text-xs text-steel-400">{o.detail}</span>
                      </span>
                    </button>
                  ))}
                  <Link href="/settings" className="flex items-center gap-3 rounded-xl border border-dashed border-steel-600 p-3 text-sm text-steel-300 transition hover:border-molten hover:text-molten">
                    <Plug className="h-5 w-5" /> Add your server
                  </Link>
                </div>
              </fieldset>
              <div className="flex flex-wrap items-end gap-4">
                <div className="w-36">
                  <label className="label" htmlFor="port">Port</label>
                  <input id="port" className="input" inputMode="numeric" placeholder="Automatic" value={port} onChange={(e) => setPort(e.target.value.replace(/\D/g, ""))} />
                </div>
                <Button variant="steel" onClick={testConnection} disabled={!targetId}><Plug className="h-4 w-4" /> Test connection</Button>
                {check && <span className={clsx("pb-2.5 text-sm", check.ok ? "text-quench" : "text-heat")}>{check.text}</span>}
              </div>
              <div className="flex flex-wrap gap-2 border-t hairline pt-5">
                <Button size="lg" onClick={() => decide("deploy")} loading={busy === "deploy"} disabled={!targetId}>
                  <Rocket className="h-4 w-4" /> Approve and deploy
                </Button>
                <Button size="lg" variant="steel" onClick={() => decide("finish")} loading={busy === "finish"}>
                  <PackageOpen className="h-4 w-4" /> Keep the source only
                </Button>
                <Button size="lg" variant="ghost" onClick={() => decide("reject")} loading={busy === "reject"}>
                  <XCircle className="h-4 w-4" /> Reject
                </Button>
              </div>
            </motion.div>
          ) : (
            <motion.div key="revise" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} className="mt-5 space-y-4">
              <label className="label" htmlFor="feedback">What should the developer change?</label>
              <textarea id="feedback" className="input min-h-[130px] text-[15px]" maxLength={4000} placeholder="Add a seasonal specials section to the menu and make the header stick to the top when scrolling." value={feedback} onChange={(e) => setFeedback(e.target.value)} />
              <Button size="lg" onClick={() => decide("revise")} loading={busy === "revise"} disabled={!feedback.trim()}>
                <MessageSquareText className="h-4 w-4" /> Send to the crew
              </Button>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </motion.section>
  );
});
