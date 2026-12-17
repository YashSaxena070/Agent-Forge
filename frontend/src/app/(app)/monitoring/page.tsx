"use client";

import clsx from "clsx";
import { motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, CircleDashed, ExternalLink, XCircle } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Alert, Empty, Panel, Spinner } from "@/components/ui";
import { AGENTS } from "@/lib/agents";
import { api } from "@/lib/api";

// ── data shapes (GET /api/v1/monitoring) ──────────────────────────────────────
type Day = { date: string; ok: number; failed: number; stopped: number; running: number };
type Stage = { stage: string; medianSeconds: number; p90Seconds: number; samples: number };
type AppHealth = {
  runId: string; app: string; url: string; target: string; deployedAt: string;
  up: boolean | null; responseSeconds: number | null; checkedAt: string | null; since: string | null;
};
type Model = { provider: string; model: string; calls: number; ok: number; failures: Record<string, number>; medianSeconds: number | null };
type Service = { name: string; up: boolean; latencyMs: number | null; detail: string | null };
type Monitoring = {
  days: number;
  generatedAt: string;
  runs: {
    counts: { started: number; ok: number; failed: number; stopped: number; running: number; waiting: number; live: number };
    successRate: number | null;
    build: { medianSeconds: number | null; p90Seconds: number | null; runs: number };
    firstTimePassRate: number | null;
    medianFixRounds: number | null;
    daily: Day[];
    stages: Stage[];
  };
  agents: { agent: string; calls: number; inputTokens: number; outputTokens: number }[];
  apps: AppHealth[];
  probeIntervalSeconds: number;
  running: number;
  platform: null | {
    services: Service[];
    llm: { provider: string; planningProvider: string | null; planningAgents: string[]; models: Model[]; since: string };
    server: { cpus?: number; load1?: number; load5?: number; memoryTotal?: number; memoryAvailable?: number; diskTotal?: number; diskFree?: number };
    runsActive: number;
  };
};

// ── chart colours: validated for the steel-850 panel (dataviz validator, dark mode) ──
// Outcome is a state, so it follows the app's temperature language: finished = quenched,
// in progress = ember, failed = heat; stopped is a deliberate neutral.
const OUTCOMES = [
  { key: "ok", label: "Succeeded", color: "#2aa9a2" },
  { key: "running", label: "In progress", color: "#d9822a" },
  { key: "failed", label: "Failed", color: "#e8466b" },
  { key: "stopped", label: "Stopped", color: "#7d8aab" },
] as const;
const STAGE_COLOR = "#d9822a";

const RANGES = [
  { days: 1, label: "24 hours" },
  { days: 7, label: "7 days" },
  { days: 30, label: "30 days" },
  { days: 90, label: "90 days" },
];

const STAGE_LABEL: Record<string, string> = {
  queued: "Queued", planning: "Plan", designing: "Design", coding: "Code", testing: "Test", fixing: "Fix",
  securing: "Security", reviewing: "Review", packaging: "Package", deploying: "Deploy",
};

function duration(seconds: number | null | undefined): string {
  if (seconds == null) return "–";
  if (seconds < 1) return `${Math.round(seconds * 1000)} ms`;
  if (seconds < 60) return `${seconds < 10 ? seconds.toFixed(1) : Math.round(seconds)} s`;
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  if (m < 60) return s ? `${m} m ${s} s` : `${m} m`;
  return `${Math.floor(m / 60)} h ${m % 60} m`;
}
/** How long ago, as a plain duration ("12 m", "3 h"), never negative. */
const elapsed = (iso: string) => {
  const secs = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  return secs < 60 ? "under a minute" : secs < 3600 ? `${Math.floor(secs / 60)} m` : secs < 86400 ? `${Math.floor(secs / 3600)} h` : `${Math.floor(secs / 86400)} d`;
};
const pct = (v: number | null | undefined) => (v == null ? "–" : `${Math.round(v * 100)}%`);
const num = (v: number) => v.toLocaleString("en-IN");
function bytes(v?: number) {
  if (!v) return "–";
  const gb = v / 1024 ** 3;
  return gb >= 10 ? `${Math.round(gb)} GB` : `${gb.toFixed(1)} GB`;
}
function dayLabel(iso: string, short = false) {
  const d = new Date(`${iso}T00:00:00`);
  return d.toLocaleDateString("en-IN", short ? { day: "numeric" } : { day: "numeric", month: "short" });
}

// ── pieces ───────────────────────────────────────────────────────────────────
function Stat({ label, value, hint, tone }: { label: string; value: string; hint?: string; tone?: "good" | "bad" | "warn" }) {
  return (
    <div className="panel px-5 py-4">
      <dt className="text-sm text-steel-300">{label}</dt>
      <dd className={clsx("mt-1 text-4xl font-light leading-none tracking-[-0.04em] tabular-nums",
        tone === "good" ? "text-quench" : tone === "bad" ? "text-heat" : tone === "warn" ? "text-molten" : "text-steel-100")}>
        {value}
      </dd>
      {hint && <p className="mt-1.5 text-xs text-steel-400">{hint}</p>}
    </div>
  );
}

function Health({ up, label }: { up: boolean | null; label?: string }) {
  if (up === null) {
    return <span className="inline-flex items-center gap-1.5 text-steel-300"><CircleDashed className="h-4 w-4" aria-hidden />{label ?? "Not checked yet"}</span>;
  }
  return up ? (
    <span className="inline-flex items-center gap-1.5 text-quench"><CheckCircle2 className="h-4 w-4" aria-hidden />{label ?? "Up"}</span>
  ) : (
    <span className="inline-flex items-center gap-1.5 text-heat"><XCircle className="h-4 w-4" aria-hidden />{label ?? "Down"}</span>
  );
}

function Meter({ label, used, detail }: { label: string; used: number | null; detail: string }) {
  const tone = used == null ? "bg-steel-600" : used >= 0.9 ? "bg-heat" : used >= 0.75 ? "bg-molten" : "bg-quench-deep";
  return (
    <div>
      <div className="flex items-baseline justify-between text-sm">
        <span className="text-steel-200">{label}</span>
        <span className="tabular-nums text-steel-100">
          {used == null ? "–" : pct(used)}
          {used != null && used >= 0.9 && <AlertTriangle className="ml-1 inline h-3.5 w-3.5 text-heat" aria-label="high" />}
        </span>
      </div>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-steel-700" role="meter" aria-label={label}
        aria-valuemin={0} aria-valuemax={100} aria-valuenow={used == null ? undefined : Math.round(used * 100)}>
        <div className={clsx("h-full rounded-full", tone)} style={{ width: `${Math.min(100, (used ?? 0) * 100)}%` }} />
      </div>
      <p className="mt-1 text-xs text-steel-400">{detail}</p>
    </div>
  );
}

function Legend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-steel-300">
      {OUTCOMES.map((o) => (
        <li key={o.key} className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ background: o.color }} aria-hidden />{o.label}
        </li>
      ))}
    </ul>
  );
}

/** Runs per day, stacked by outcome. Hover a day for its numbers; the table below has them all. */
function RunsChart({ days }: { days: Day[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 720, H = 220, top = 12, bottom = 24, left = 28, right = 4;
  const max = Math.max(1, ...days.map((d) => d.ok + d.running + d.failed + d.stopped));
  const ticks = max <= 4 ? Array.from({ length: max + 1 }, (_, i) => i) : [0, Math.round(max / 2), max];
  const plotH = H - top - bottom;
  const step = (W - left - right) / days.length;
  const barW = Math.max(3, Math.min(28, step * 0.62));
  const y = (v: number) => top + plotH - (v / max) * plotH;
  const labelEvery = days.length > 31 ? 14 : days.length > 10 ? 5 : 1;

  return (
    <div className="relative" onMouseLeave={() => setHover(null)}>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Runs per day by outcome">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={left} x2={W - right} y1={y(t)} y2={y(t)} className="stroke-steel-700" strokeWidth={1} strokeDasharray={t === 0 ? undefined : "2 4"} />
            <text x={left - 6} y={y(t) + 4} textAnchor="end" className="fill-steel-400 text-[11px] tabular-nums">{t}</text>
          </g>
        ))}
        {days.map((d, i) => {
          const cx = left + step * i + step / 2;
          let acc = 0;
          const segs = OUTCOMES.map((o) => ({ ...o, v: d[o.key] })).filter((s) => s.v > 0);
          return (
            <g key={d.date} opacity={hover === null || hover === i ? 1 : 0.45}>
              {segs.map((s, j) => {
                const y0 = y(acc), y1 = y(acc + s.v);
                acc += s.v;
                const last = j === segs.length - 1;
                const h = Math.max(1, y0 - y1 - (last ? 0 : 2)); // 2px surface gap between segments
                return last ? (
                  <path key={s.key} fill={s.color}
                    d={`M${cx - barW / 2},${y0} V${y0 - h + 4} q0,-4 4,-4 H${cx + barW / 2 - 4} q4,0 4,4 V${y0} Z`} />
                ) : (
                  <rect key={s.key} x={cx - barW / 2} y={y0 - h} width={barW} height={h} fill={s.color} />
                );
              })}
              {i % labelEvery === 0 && (
                <text x={cx} y={H - 6} textAnchor="middle" className="fill-steel-400 text-[11px]">{dayLabel(d.date, days.length > 10)}</text>
              )}
              <rect x={left + step * i} y={top} width={step} height={plotH} fill="transparent" onMouseEnter={() => setHover(i)} />
            </g>
          );
        })}
      </svg>
      {hover !== null && (
        <div className="pointer-events-none absolute top-2 z-10 min-w-[150px] rounded-lg border border-steel-600 bg-steel-900/95 px-3 py-2 text-xs shadow-panel"
          style={{ left: `clamp(0px, calc(${((left + step * hover + step / 2) / W) * 100}% - 75px), calc(100% - 160px))` }}>
          <p className="mb-1 font-semibold text-steel-100">{dayLabel(days[hover].date)}</p>
          {OUTCOMES.map((o) => (
            <p key={o.key} className="flex items-center justify-between gap-4 text-steel-300">
              <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-sm" style={{ background: o.color }} />{o.label}</span>
              <span className="tabular-nums text-steel-100">{days[hover][o.key]}</span>
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

/** Median time per pipeline stage, as horizontal bars; p90 and sample count on hover. */
function StagesChart({ stages }: { stages: Stage[] }) {
  const max = Math.max(1, ...stages.map((s) => s.medianSeconds));
  return (
    <ul className="space-y-2.5">
      {stages.map((s) => (
        <li key={s.stage} className="group grid grid-cols-[72px_1fr_76px] items-center gap-3 text-sm"
          title={`${STAGE_LABEL[s.stage] ?? s.stage}: median ${duration(s.medianSeconds)}, p90 ${duration(s.p90Seconds)}, ${s.samples} runs`}>
          <span className="text-steel-300">{STAGE_LABEL[s.stage] ?? s.stage}</span>
          <span className="h-3 rounded-r bg-steel-800">
            <motion.span className="block h-full rounded-r-[4px] group-hover:brightness-110" style={{ background: STAGE_COLOR }}
              initial={{ width: 0 }} animate={{ width: `${Math.max(1.5, (s.medianSeconds / max) * 100)}%` }} transition={{ duration: 0.5 }} />
          </span>
          <span className="text-right tabular-nums text-steel-100">{duration(s.medianSeconds)}</span>
        </li>
      ))}
    </ul>
  );
}

// ── page ─────────────────────────────────────────────────────────────────────
export default function MonitoringPage() {
  const [days, setDays] = useState(7);
  const [data, setData] = useState<Monitoring | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setData(await api.engine<Monitoring>(`/api/v1/monitoring?days=${days}`));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load monitoring data");
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    setLoading(true);
    void load();
    const timer = setInterval(load, 30_000);
    return () => clearInterval(timer);
  }, [load]);

  const r = data?.runs;
  const down = data?.apps.filter((a) => a.up === false).length ?? 0;
  const tokens = useMemo(() => (data?.agents ?? []).reduce((t, a) => t + a.inputTokens + a.outputTokens, 0), [data]);
  const srv = data?.platform?.server;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <p className="text-steel-300">How your builds, apps and the platform are doing</p>
          <h1 className="display mt-1 text-5xl">Monitoring</h1>
        </div>
        <div className="flex flex-col-reverse items-start gap-2 sm:flex-row sm:items-center sm:gap-3">
          {data && <span className="text-xs text-steel-400">Updated {elapsed(data.generatedAt) === "under a minute" ? "just now" : `${elapsed(data.generatedAt)} ago`}{loading && " · refreshing"}</span>}
          <div className="flex gap-1.5" role="radiogroup" aria-label="Time range">
            {RANGES.map((x) => (
              <button key={x.days} role="radio" aria-checked={days === x.days} onClick={() => setDays(x.days)}
                className={clsx("whitespace-nowrap rounded-full border px-3.5 py-1.5 text-[13px] font-semibold transition-colors",
                  days === x.days ? "border-transparent bg-white text-steel-950" : "border-white/10 text-steel-300 hover:border-white/25 hover:text-steel-100")}>
                {x.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {error && <Alert>{error}</Alert>}
      {!data && !error && <div className="flex justify-center py-20"><Spinner className="h-6 w-6" /></div>}

      {data && r && (
        <>
          <dl className="grid gap-4 sm:grid-cols-2 xl:grid-cols-6">
            <Stat label="Runs started" value={num(r.counts.started)} hint={`${r.counts.running} in progress · ${r.counts.waiting} waiting for you`} />
            <Stat label="Success rate" value={pct(r.successRate)} hint={`${r.counts.ok} succeeded · ${r.counts.failed} failed`}
              tone={r.successRate == null ? undefined : r.successRate >= 0.8 ? "good" : r.successRate >= 0.5 ? "warn" : "bad"} />
            <Stat label="Median build time" value={duration(r.build.medianSeconds)} hint={r.build.p90Seconds ? `9 in 10 under ${duration(r.build.p90Seconds)}` : "prompt to ready for approval"} />
            <Stat label="Tests passed first time" value={pct(r.firstTimePassRate)}
              hint={r.medianFixRounds != null ? `typically ${r.medianFixRounds} fix round${r.medianFixRounds === 1 ? "" : "s"}` : "no finished builds yet"} />
            <Stat label="Apps live" value={num(data.apps.length)} hint={down ? `${down} not answering` : data.apps.length ? "all answering" : "none deployed"}
              tone={down ? "bad" : data.apps.length ? "good" : undefined} />
            <Stat label="Tokens used" value={tokens >= 1e6 ? `${(tokens / 1e6).toFixed(1)}M` : tokens >= 1e3 ? `${Math.round(tokens / 1e3)}k` : String(tokens)}
              hint={`${num(data.agents.reduce((t, a) => t + a.calls, 0))} model calls`} />
          </dl>

          <div className="grid gap-6 xl:grid-cols-5">
            <Panel className="xl:col-span-3" title="Runs per day" description="Each column is one day; hover it for the numbers" action={<Legend />}>
              {r.counts.started === 0 ? <Empty>No runs in this range yet.</Empty> : (
                <>
                  <RunsChart days={r.daily} />
                  <details className="mt-3 text-sm">
                    <summary className="cursor-pointer text-steel-400 hover:text-steel-200">Show as a table</summary>
                    <table className="mt-2 w-full text-left tabular-nums">
                      <thead className="text-steel-400"><tr><th className="py-1 font-medium">Day</th>{OUTCOMES.map((o) => <th key={o.key} className="py-1 text-right font-medium">{o.label}</th>)}</tr></thead>
                      <tbody>
                        {r.daily.filter((d) => d.ok + d.failed + d.stopped + d.running > 0).map((d) => (
                          <tr key={d.date} className="border-t hairline text-steel-200"><td className="py-1">{dayLabel(d.date)}</td>{OUTCOMES.map((o) => <td key={o.key} className="py-1 text-right">{d[o.key]}</td>)}</tr>
                        ))}
                      </tbody>
                    </table>
                  </details>
                </>
              )}
            </Panel>
            <Panel className="xl:col-span-2" title="Time per stage" description="Median per build; hover a bar for p90">
              {r.stages.length ? <StagesChart stages={r.stages} /> : <Empty>Stage times appear after the first build.</Empty>}
            </Panel>
          </div>

          <Panel title="Deployed apps" description={data.probeIntervalSeconds ? `Health-checked every ${data.probeIntervalSeconds} s by the engine` : "Health checks are turned off (APP_PROBE_INTERVAL_SECONDS=0)"} bodyClassName="p-0">
            {data.apps.length === 0 ? <div className="p-5"><Empty>Nothing deployed right now.</Empty></div> : (
              <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] whitespace-nowrap text-left text-sm">
                <thead className="text-steel-400"><tr className="border-b hairline">
                  <th className="px-5 py-2.5 font-medium">App</th><th className="px-5 py-2.5 font-medium">Status</th>
                  <th className="px-5 py-2.5 text-right font-medium">Response</th><th className="px-5 py-2.5 font-medium">Server</th><th className="px-5 py-2.5 font-medium">Address</th>
                </tr></thead>
                <tbody>
                  {data.apps.map((a) => (
                    <tr key={a.runId} className="border-b hairline last:border-0">
                      <td className="px-5 py-3 font-semibold text-steel-100"><Link href={`/runs/${a.runId}`} className="hover:text-molten">{a.app}</Link></td>
                      <td className="px-5 py-3"><Health up={a.up} label={a.up == null ? undefined : `${a.up ? "Up" : "Down"}${a.since ? ` for ${elapsed(a.since)}` : ""}`} /></td>
                      <td className="px-5 py-3 text-right tabular-nums text-steel-200">{a.responseSeconds == null ? "–" : duration(a.responseSeconds)}</td>
                      <td className="px-5 py-3 text-steel-300">{a.target}</td>
                      <td className="px-5 py-3"><a href={a.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-steel-300 hover:text-molten">{a.url}<ExternalLink className="h-3.5 w-3.5" /></a></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </Panel>

          <Panel title="Model usage by agent" description="Calls and tokens of your runs in this range" bodyClassName="p-0">
            {data.agents.length === 0 ? <div className="p-5"><Empty>No model calls yet.</Empty></div> : (
              <div className="overflow-x-auto">
              <table className="w-full min-w-[460px] whitespace-nowrap text-left text-sm tabular-nums">
                <thead className="text-steel-400"><tr className="border-b hairline">
                  <th className="px-5 py-2.5 font-medium">Agent</th><th className="px-5 py-2.5 text-right font-medium">Calls</th>
                  <th className="px-5 py-2.5 text-right font-medium">Tokens in</th><th className="px-5 py-2.5 text-right font-medium">Tokens out</th>
                  {data.platform && <th className="px-5 py-2.5 font-medium">Provider</th>}
                </tr></thead>
                <tbody>
                  {data.agents.map((a) => (
                    <tr key={a.agent} className="border-b hairline last:border-0 text-steel-200">
                      <td className="px-5 py-2.5 text-steel-100">{AGENTS[a.agent]?.name ?? a.agent}</td>
                      <td className="px-5 py-2.5 text-right">{num(a.calls)}</td>
                      <td className="px-5 py-2.5 text-right">{num(a.inputTokens)}</td>
                      <td className="px-5 py-2.5 text-right">{num(a.outputTokens)}</td>
                      {data.platform && (
                        <td className="px-5 py-2.5 text-steel-300">
                          {data.platform.llm.planningAgents.includes(a.agent) ? data.platform.llm.planningProvider : data.platform.llm.provider}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </Panel>

          {data.platform && (
            <>
              <h2 className="display pt-4 text-3xl text-steel-200">Platform</h2>
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
                <Panel title="Services" description="Checked when this page loads">
                  <ul className="space-y-3 text-sm">
                    {data.platform.services.map((s) => (
                      <li key={s.name} className="flex items-start justify-between gap-3">
                        <div>
                          <p className="font-semibold text-steel-100">{s.name}</p>
                          {s.detail && <p className="max-w-[240px] truncate text-xs text-steel-400" title={s.detail}>{s.detail}</p>}
                        </div>
                        <div className="text-right">
                          <Health up={s.up} />
                          {s.latencyMs != null && s.name !== "Engine" && <p className="whitespace-nowrap text-xs tabular-nums text-steel-400">{s.latencyMs} ms</p>}
                        </div>
                      </li>
                    ))}
                  </ul>
                </Panel>
                <Panel title="Server" description="The machine the engine runs on">
                  <div className="space-y-4">
                    <Meter label="CPU load" used={srv?.load1 != null && srv.cpus ? srv.load1 / srv.cpus : null}
                      detail={srv?.load1 != null ? `load ${srv.load1} / ${srv.cpus} cores (5 min: ${srv.load5})` : "not available"} />
                    <Meter label="Memory" used={srv?.memoryTotal && srv.memoryAvailable != null ? 1 - srv.memoryAvailable / srv.memoryTotal : null}
                      detail={`${bytes(srv?.memoryAvailable)} free of ${bytes(srv?.memoryTotal)}`} />
                    <Meter label="Disk" used={srv?.diskTotal && srv.diskFree != null ? 1 - srv.diskFree / srv.diskTotal : null}
                      detail={`${bytes(srv?.diskFree)} free of ${bytes(srv?.diskTotal)} (workspaces and app builds)`} />
                  </div>
                </Panel>
                <Panel title="LLM providers" description={`Since the engine started, ${elapsed(data.platform.llm.since)} ago`} bodyClassName="p-0">
                  {data.platform.llm.models.length === 0 ? <div className="p-5"><Empty>No model calls since the engine started.</Empty></div> : (
                    <ul className="divide-y divide-steel-700/70 text-sm">
                      {data.platform.llm.models.map((m) => {
                        const rate = m.calls ? m.ok / m.calls : null;
                        const fails = Object.entries(m.failures);
                        return (
                          <li key={`${m.provider}/${m.model}`} className="px-5 py-3">
                            <div className="flex items-baseline justify-between gap-3">
                              <p className="min-w-0 truncate font-semibold text-steel-100" title={m.model}>{m.model}</p>
                              <span className={clsx("whitespace-nowrap tabular-nums", rate == null ? "text-steel-300" : rate >= 0.95 ? "text-quench" : rate >= 0.8 ? "text-molten" : "text-heat")}>{pct(rate)} ok</span>
                            </div>
                            <p className="mt-0.5 text-xs text-steel-400">
                              {m.provider} · {num(m.calls)} calls · median {duration(m.medianSeconds)}
                              {fails.length > 0 && <> · {fails.map(([k, v]) => `${v} ${k.replace("_", " ")}`).join(", ")}</>}
                            </p>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </Panel>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
