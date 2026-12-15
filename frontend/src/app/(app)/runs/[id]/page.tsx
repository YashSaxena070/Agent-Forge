"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, CircleStop, Download, Play, RotateCcw, Timer, Trash2, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { SparkBurst } from "@/components/embers";
import { ForgeLine, type LineState } from "@/components/forge-line";
import { Activity } from "@/components/run/activity";
import { ApprovalPanel } from "@/components/run/approval";
import { Crew } from "@/components/run/crew";
import { FilesView } from "@/components/run/files";
import { LiveCard } from "@/components/run/live-card";
import { PreviewView } from "@/components/run/preview";
import { QualityView } from "@/components/run/quality";
import { SpecView } from "@/components/run/spec";
import { StatusPill } from "@/components/status-pill";
import { useToast } from "@/components/toast";
import { Alert, Button, Spinner } from "@/components/ui";
import { api, streamRunEvents } from "@/lib/api";
import { AGENTS, STAGES, stageIndex } from "@/lib/agents";
import { ACTIVE, CANCELLABLE } from "@/lib/status";
import type { Run, RunEvent, RunStatus } from "@/lib/types";

const ALL_TABS = ["Activity", "Preview", "Files", "Quality", "Spec"] as const;
type Tab = (typeof ALL_TABS)[number];

/** Which station sent the build back to the developer, and how to say it. */
const FIX_GATES: Record<string, { stage: string; label: string }> = {
  test: { stage: "test", label: "tests failed" },
  security: { stage: "secure", label: "security issue" },
  review: { stage: "review", label: "review notes" },
  feedback: { stage: "approve", label: "your changes" },
};

function useElapsed(run: Run | null) {
  const [now, setNow] = useState(Date.now());
  const running = !!run && ACTIVE.includes(run.status);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [running]);
  if (!run) return "";
  const end = running ? now : new Date(run.updatedAt).getTime();
  const s = Math.max(0, Math.round((end - new Date(run.createdAt).getTime()) / 1000));
  return s >= 3600 ? `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
}

/** A button that asks "are you sure?" by changing its own label for a few seconds. */
function ConfirmButton({
  onConfirm,
  children,
  confirmLabel,
  busy,
  variant = "danger",
}: {
  onConfirm: () => void;
  children: React.ReactNode;
  confirmLabel: string;
  busy?: boolean;
  variant?: "danger" | "steel" | "ghost";
}) {
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    if (!armed) return;
    const t = setTimeout(() => setArmed(false), 3500);
    return () => clearTimeout(t);
  }, [armed]);
  return (
    <Button
      variant={armed ? "danger" : variant}
      loading={busy}
      onClick={() => {
        if (armed) {
          setArmed(false);
          onConfirm();
        } else setArmed(true);
      }}
    >
      <AnimatePresence mode="wait" initial={false}>
        <motion.span key={armed ? "armed" : "idle"} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} className="inline-flex items-center gap-2">
          {armed ? confirmLabel : children}
        </motion.span>
      </AnimatePresence>
    </Button>
  );
}

export default function RunPage({ params }: { params: { id: string } }) {
  const router = useRouter();
  const toast = useToast();
  const [run, setRun] = useState<Run | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [tab, setTab] = useState<Tab>("Activity");
  const [error, setError] = useState<string | null>(null);
  const [hint, setHint] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [filesVersion, setFilesVersion] = useState(0);
  const [burst, setBurst] = useState(0);
  const [liveFrom, setLiveFrom] = useState(Number.MAX_SAFE_INTEGER);
  const refreshTimer = useRef<ReturnType<typeof setTimeout>>();
  const prevStatus = useRef<RunStatus | null>(null);
  const elapsed = useElapsed(run);

  const load = useCallback(async () => {
    try {
      const r = await api.engine<Run>(`/api/v1/runs/${params.id}`);
      if (prevStatus.current && prevStatus.current !== "deployed" && r.status === "deployed") {
        setBurst((b) => b + 1);
        toast.success("Your app is live", r.deployment?.url);
      }
      prevStatus.current = r.status;
      setRun(r);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load this app");
    }
  }, [params.id, toast]);

  useEffect(() => {
    void load();
    let historyDone = false;
    const historyTimer = setTimeout(() => {
      historyDone = true;
    }, 1200);
    const stop = streamRunEvents(params.id, 0, (ev) => {
      setEvents((prev) => (prev.some((p) => p.id === ev.id) ? prev : [...prev, ev]));
      if (!historyDone) setLiveFrom(ev.id);
      if (ev.type !== "agent.started") {
        clearTimeout(refreshTimer.current);
        refreshTimer.current = setTimeout(() => {
          void load();
          setFilesVersion((v) => v + 1);
        }, 400);
      }
    });
    return () => {
      stop();
      clearTimeout(historyTimer);
      clearTimeout(refreshTimer.current);
    };
  }, [params.id, load]);

  const lastActive = useMemo<RunStatus>(() => {
    const statuses = events.filter((e) => e.type === "run.status").map((e) => (e.data?.status as RunStatus) ?? "queued");
    return [...statuses].reverse().find((s) => s !== "failed" && s !== "rejected" && s !== "cancelled") ?? "queued";
  }, [events]);

  const fix = useMemo(() => {
    const last = [...events].reverse().find((e) => e.type === "run.status");
    if (!last || last.data?.status !== "fixing") return null;
    const gate = FIX_GATES[(last.data?.gate as string) ?? "test"] ?? FIX_GATES.test;
    const attempt = last.data?.attempt as number | undefined;
    const max = last.data?.maxAttempts as number | undefined;
    return { ...gate, attempt, max };
  }, [events]);

  // bumps only when the developer changed files, so the preview reloads when there is something new to see
  const codeVersion = useMemo(() => events.filter((e) => e.agent === "developer" && e.type === "agent.completed").length, [events]);

  const deployError = useMemo(() => {
    const last = [...events].reverse().find((e) => e.type === "approval.required");
    return (last?.data?.deployError as string | null) ?? null;
  }, [events]);

  const working = useMemo(() => {
    const last = [...events].reverse().find((e) => e.type === "agent.started" || e.type === "agent.completed");
    return last?.type === "agent.started" ? last : null;
  }, [events]);

  const act = useCallback(
    async (name: string, fn: () => Promise<unknown>, success?: string) => {
      setBusy(name);
      try {
        await fn();
        if (success) toast.success(success);
        await load();
      } catch (e) {
        toast.error(`Could not ${name}`, e instanceof Error ? e.message : undefined);
      } finally {
        setBusy(null);
      }
    },
    [load, toast],
  );

  const retry = () =>
    act("resume the run", async () => {
      await api.engine(`/api/v1/runs/${params.id}/retry`, api.post({ hint: hint || undefined }));
      setHint("");
    }, "Back in the forge");
  const cancel = () => act("cancel the run", () => api.engine(`/api/v1/runs/${params.id}/cancel`, { method: "POST" }), "Run cancelled");
  const stopApp = () => act("stop the app", () => api.engine(`/api/v1/runs/${params.id}/undeploy`, { method: "POST" }), "App stopped");
  async function remove() {
    setBusy("delete");
    try {
      await api.engine(`/api/v1/runs/${params.id}`, { method: "DELETE" });
      toast.success("App deleted", run?.appName ?? undefined);
      router.push("/dashboard");
    } catch (e) {
      toast.error("Could not delete the app", e instanceof Error ? e.message : undefined);
      setBusy(null);
    }
  }

  if (!run) {
    return error ? <Alert>{error}</Alert> : <div className="grid place-items-center py-32"><Spinner className="h-7 w-7" /></div>;
  }

  const failed = run.status === "failed" || run.status === "rejected";
  const cancelled = run.status === "cancelled";
  const effective = failed || cancelled ? lastActive : run.status;
  const state: LineState =
    run.status === "deployed" || run.status === "completed"
      ? "done"
      : run.status === "awaiting_approval"
        ? "waiting"
        : failed
          ? "failed"
          : cancelled
            ? "idle"
            : "running";
  const fixing = run.status === "fixing";
  const codeIdx = STAGES.findIndex((s) => s.key === "code");
  const active = fixing ? codeIdx : stageIndex(effective);
  const fixFrom = fix ? STAGES.findIndex((s) => s.key === fix.stage) : undefined;
  const fixLabel = fix ? `${fix.label}${fix.attempt && fix.max && fix.stage !== "approve" ? ` · ${fix.attempt}/${fix.max}` : ""}` : undefined;
  const caption =
    state === "waiting" ? "your turn" : state === "failed" ? "stopped here" : cancelled ? "cancelled here" : state === "running" ? (fixing ? "repairing" : "working") : undefined;
  const live = run.status === "deployed" && run.deployment && run.deployment.status !== "stopped";
  const workingAgent = working ? AGENTS[working.agent] ?? AGENTS.system : null;
  const canCancel = CANCELLABLE.includes(run.status) && !!run.executing;
  const canDelete = !run.executing && !ACTIVE.includes(run.status) && !live;
  const tabs = ALL_TABS.filter((t) => t !== "Preview" || run.stack === "static");

  return (
    <div className="space-y-8">
      <SparkBurst fire={burst} />

      <div>
        <Link href="/dashboard" className="inline-flex items-center gap-1.5 text-sm text-steel-300 transition hover:text-steel-100">
          <ArrowLeft className="h-4 w-4" /> All apps
        </Link>
        <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-3">
              <motion.h1 layout className="display text-5xl uppercase sm:text-6xl">{run.appName ?? "New app"}</motion.h1>
              <StatusPill status={run.status} />
            </div>
            <p className="mt-2 line-clamp-2 max-w-3xl text-steel-300">{run.prompt}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="mr-1 inline-flex items-center gap-1.5 text-sm tabular-nums text-steel-300">
              <Timer className="h-4 w-4" /> {elapsed}
            </span>
            {canCancel && (
              <ConfirmButton onConfirm={cancel} busy={busy === "cancel the run"} confirmLabel="Click again to cancel" variant="ghost">
                <CircleStop className="h-4 w-4" /> Cancel
              </ConfirmButton>
            )}
            {canDelete && (
              <ConfirmButton onConfirm={remove} busy={busy === "delete"} confirmLabel="Click again to delete" variant="ghost">
                <Trash2 className="h-4 w-4" /> Delete
              </ConfirmButton>
            )}
            <a href={`/api/proxy/engine/api/v1/runs/${run.id}/download`}>
              <Button variant="steel"><Download className="h-4 w-4" /> Source</Button>
            </a>
          </div>
        </div>
      </div>

      <section className="panel px-5 pb-5 sm:px-7">
        <ForgeLine active={active} state={state} fixing={fixing} fixFrom={fixFrom} fixLabel={fixLabel} caption={caption} />
        <AnimatePresence mode="wait">
          {state === "running" && workingAgent && working && (
            <motion.div
              key={working.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              className="mt-5 flex items-center gap-3 rounded-xl bg-steel-900/70 px-4 py-3 text-sm"
            >
              <workingAgent.icon className="h-4 w-4 shrink-0 text-ember" />
              <span className="font-semibold">{workingAgent.name}</span>
              <span className="truncate text-steel-300">{working.message}</span>
              <span className="ml-auto flex gap-1">
                {[0, 1, 2].map((i) => (
                  <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-ember" style={{ animationDelay: `${i * 0.15}s` }} />
                ))}
              </span>
            </motion.div>
          )}
        </AnimatePresence>
      </section>

      {error && <Alert>{error}</Alert>}

      <AnimatePresence mode="popLayout">
        {run.status === "awaiting_approval" && !run.executing && (
          <ApprovalPanel key="approval" run={run} deployError={deployError} onDone={load} />
        )}
        {live && <LiveCard key="live" run={run} onStop={stopApp} busy={busy === "stop the app"} />}
        {(run.status === "failed" || cancelled) && !run.executing && (
          <motion.section
            key="stopped"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className={clsx("rounded-3xl border p-6", cancelled ? "border-steel-600 bg-steel-850/70" : "border-heat/40 bg-heat/[0.06]")}
          >
            <div className="flex items-center gap-3">
              {cancelled ? <CircleStop className="h-6 w-6 text-steel-300" /> : <TriangleAlert className="h-6 w-6 text-heat" />}
              <h2 className="display text-4xl uppercase">
                {cancelled ? "Cancelled" : "The run stopped"} at {STAGES[stageIndex(lastActive)].label.toLowerCase()}
              </h2>
            </div>
            <p className={clsx("mt-3 whitespace-pre-wrap text-sm", cancelled ? "text-steel-300" : "text-[#ffc2cf]")}>
              {cancelled ? "Everything the crew finished is kept. Resume to carry on from the last finished step." : run.error}
            </p>
            <div className="mt-5 flex flex-wrap gap-3">
              {!cancelled && (
                <input
                  className="input max-w-xl flex-1"
                  placeholder="Optional: a hint for the developer, like 'remove the broken link to /specials'"
                  value={hint}
                  onChange={(e) => setHint(e.target.value)}
                  maxLength={2000}
                />
              )}
              <Button onClick={retry} loading={busy === "resume the run"}>
                {cancelled ? <Play className="h-4 w-4" /> : <RotateCcw className="h-4 w-4" />} {cancelled ? "Resume" : "Retry"}
              </Button>
            </div>
          </motion.section>
        )}
      </AnimatePresence>

      <div className="grid gap-6 xl:grid-cols-[1fr_300px]">
        <section className="panel min-w-0">
          <div className="flex gap-1 overflow-x-auto border-b hairline px-3 pt-2" role="tablist">
            {tabs.map((t) => (
              <button
                key={t}
                role="tab"
                aria-selected={tab === t}
                onClick={() => setTab(t)}
                className={clsx("relative px-4 pb-3 pt-2 text-sm font-semibold transition-colors", tab === t ? "text-steel-100" : "text-steel-400 hover:text-steel-200")}
              >
                {t}
                {t === "Preview" && <span className="ml-1.5 rounded-full bg-molten/15 px-1.5 py-px text-[10px] font-bold uppercase tracking-wide text-molten">live</span>}
                {tab === t && <motion.span layoutId="run-tab" className="absolute inset-x-2 -bottom-px h-0.5 rounded-full bg-molten" />}
              </button>
            ))}
          </div>
          <div className="p-5 sm:p-6">
            <AnimatePresence mode="wait">
              <motion.div key={tab} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.18 }}>
                {tab === "Activity" && <Activity events={events} liveFrom={liveFrom} />}
                {tab === "Preview" && <PreviewView runId={run.id} version={codeVersion} />}
                {tab === "Files" && <FilesView runId={run.id} version={filesVersion} />}
                {tab === "Quality" && <QualityView run={run} />}
                {tab === "Spec" && <SpecView run={run} />}
              </motion.div>
            </AnimatePresence>
          </div>
        </section>
        <aside className="panel h-fit p-5">
          <h2 className="font-display text-2xl font-bold">The crew</h2>
          <p className="mb-4 text-sm text-steel-400">Who is working, and how much of the model they used.</p>
          <Crew run={run} events={events} />
        </aside>
      </div>
    </div>
  );
}
