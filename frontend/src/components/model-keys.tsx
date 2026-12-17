"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowUpRight, Check, ChevronDown, Eye, EyeOff, KeyRound, Lock, Plus, Trash2, Zap } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Panel, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import type { ModelKey, ModelKeys } from "@/lib/types";

type Slot = "main" | "planning";

/** The signed-in user's model keys (bring your own key). */
export function useModelKeys() {
  const [keys, setKeys] = useState<ModelKeys | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    try {
      setKeys(await api.engine<ModelKeys>("/api/v1/llm-keys"));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load your model keys");
    }
  }, []);
  useEffect(() => {
    void reload();
  }, [reload]);
  return { keys, setKeys, error, reload };
}

/** Pick a provider, paste a key, save: the engine checks the key before storing it (encrypted). */
export function ModelKeyForm({
  keys,
  slot = "main",
  current,
  onSaved,
  onCancel,
}: {
  keys: ModelKeys;
  slot?: Slot;
  current?: ModelKey | null;
  onSaved: (next: ModelKeys) => void;
  onCancel?: () => void;
}) {
  const providers = slot === "planning" ? keys.providers.filter((p) => !p.needsEndpoint) : keys.providers;
  const first = slot === "planning" ? providers.find((p) => p.id === "groq") ?? providers[0] : providers[0];
  const [provider, setProvider] = useState(current?.provider ?? first?.id ?? "");
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState(current?.customModel ? current.model : "");
  const [endpoint, setEndpoint] = useState(current?.endpoint ?? "");
  const [show, setShow] = useState(false);
  const [advanced, setAdvanced] = useState(Boolean(current?.customModel));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const info = providers.find((p) => p.id === provider);
  const keepsKey = Boolean(current && current.provider === provider && current.keyHint);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const next = await api.engine<ModelKeys>(`/api/v1/llm-keys/${slot}`, {
        method: "PUT",
        body: JSON.stringify({ provider, apiKey: apiKey.trim() || null, model: model.trim() || null, endpoint: endpoint.trim() || null }),
      });
      setApiKey("");
      onSaved(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the key");
    } finally {
      setBusy(false);
    }
  }

  if (!info) return null;
  return (
    <form onSubmit={save} className="space-y-5">
      <fieldset>
        <legend className="label">Provider</legend>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {providers.map((p) => (
            <button
              key={p.id}
              type="button"
              aria-pressed={provider === p.id}
              onClick={() => {
                setProvider(p.id);
                setError(null);
                if (p.needsEndpoint && !endpoint) setEndpoint(p.defaultEndpoint ?? "");
              }}
              className={clsx(
                "group relative rounded-2xl border p-3.5 text-left transition",
                provider === p.id ? "border-molten/60 bg-molten/[0.07] shadow-[0_0_0_1px_rgba(180,160,255,0.15)]" : "border-white/[0.07] bg-white/[0.02] hover:border-white/20",
              )}
            >
              <span className="flex items-center justify-between gap-2">
                <span className="font-medium text-steel-100">{p.name}</span>
                <span className={clsx("rounded-full px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider", p.free ? "bg-quench/10 text-quench" : "bg-white/[0.06] text-steel-300")}>
                  {p.free ? "free" : "paid"}
                </span>
              </span>
              <span className="mt-1 block text-xs leading-relaxed text-steel-400">{p.note}</span>
              {provider === p.id && <Check className="absolute bottom-3 right-3 h-4 w-4 text-molten" />}
            </button>
          ))}
        </div>
      </fieldset>

      {info.needsKey && (
        <div>
          <div className="flex items-baseline justify-between gap-3">
            <label htmlFor={`key-${slot}`} className="label">{info.name} API key</label>
            {info.keyUrl && (
              <a href={info.keyUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs font-medium text-molten hover:text-whitehot">
                Get {info.free ? "a free" : "a"} key <ArrowUpRight className="h-3.5 w-3.5" />
              </a>
            )}
          </div>
          <div className="relative">
            <input
              id={`key-${slot}`}
              className="input pr-11 font-mono text-sm"
              type={show ? "text" : "password"}
              autoComplete="off"
              spellCheck={false}
              required={!keepsKey}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={keepsKey ? `Saved key ${current?.keyHint} (leave empty to keep it)` : "Paste your key"}
            />
            <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide key" : "Show key"} className="absolute inset-y-0 right-0 grid w-11 place-items-center text-steel-400 hover:text-steel-100">
              {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
        </div>
      )}

      {info.needsEndpoint && (
        <div>
          <label htmlFor={`endpoint-${slot}`} className="label">Endpoint</label>
          <input id={`endpoint-${slot}`} className="input font-mono text-sm" value={endpoint} onChange={(e) => setEndpoint(e.target.value)} placeholder={info.defaultEndpoint ?? "http://host:11434/v1"} />
          <p className="mt-1.5 text-xs text-steel-400">The engine must be able to reach it. From Docker, use http://host.docker.internal:11434/v1.</p>
        </div>
      )}

      <div>
        <button type="button" onClick={() => setAdvanced(!advanced)} className="flex items-center gap-1.5 text-sm text-steel-300 hover:text-steel-100">
          <ChevronDown className={clsx("h-4 w-4 transition", advanced && "rotate-180")} /> Choose a model
        </button>
        <AnimatePresence initial={false}>
          {advanced && (
            <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
              <input
                aria-label="Model"
                className="input mt-2 font-mono text-sm"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder={`${info.defaultModel} (default)`}
              />
              <p className="mt-1.5 text-xs text-steel-400">Leave empty to use {info.defaultModel}, with automatic fallbacks when it is busy.</p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {error && <Alert>{error}</Alert>}

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" loading={busy}>
          <KeyRound className="h-4 w-4" /> {busy ? "Checking the key" : "Save and check"}
        </Button>
        {onCancel && (
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
        <span className="flex items-center gap-1.5 text-xs text-steel-400">
          <Lock className="h-3.5 w-3.5" /> Stored encrypted. Only the last four characters are shown again.
        </span>
      </div>
    </form>
  );
}

function SavedKey({ slot, saved, onRemove, onChange }: { slot: Slot; saved: ModelKey; onRemove: () => void; onChange: () => void }) {
  const [test, setTest] = useState<{ ok: boolean; message: string } | "running" | null>(null);
  async function run() {
    setTest("running");
    try {
      setTest(await api.engine<{ ok: boolean; message: string }>(`/api/v1/llm-keys/${slot}/test`, { method: "POST" }));
    } catch (e) {
      setTest({ ok: false, message: e instanceof Error ? e.message : "Test failed" });
    }
  }
  return (
    <div className="rounded-2xl border border-white/[0.07] bg-white/[0.02] p-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-molten/10 text-molten">
            {slot === "planning" ? <Zap className="h-5 w-5" /> : <KeyRound className="h-5 w-5" />}
          </span>
          <div className="min-w-0">
            <p className="font-medium text-steel-100">
              {saved.providerName} <span className="ml-1 font-mono text-xs text-steel-400">{saved.keyHint ?? "no key needed"}</span>
            </p>
            <p className="truncate font-mono text-xs text-steel-400" title={saved.model}>{saved.model}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="steel" onClick={run} loading={test === "running"}>Send a test message</Button>
          <Button size="sm" variant="ghost" onClick={onChange}>Change</Button>
          <Button size="sm" variant="ghost" onClick={onRemove} aria-label="Remove key"><Trash2 className="h-4 w-4" /></Button>
        </div>
      </div>
      {test && test !== "running" && (
        <p className={clsx("mt-3 text-sm", test.ok ? "text-quench" : "text-heat")}>{test.ok ? `Works: ${test.message}` : test.message}</p>
      )}
    </div>
  );
}

/** Settings: the user's own model and key, plus an optional fast model for planning. */
export function ModelKeysPanel() {
  const { keys, setKeys, error, reload } = useModelKeys();
  const [editing, setEditing] = useState<Slot | null>(null);

  async function remove(slot: Slot) {
    const text = slot === "main" ? "Remove your API key? New builds cannot start until you add one again." : "Remove the planning model?";
    if (!window.confirm(text)) return;
    await api.engine(`/api/v1/llm-keys/${slot}`, { method: "DELETE" });
    await reload();
  }

  const title = <span className="flex items-center gap-2"><KeyRound className="h-5 w-5 text-molten" /> Model and API key</span>;
  if (!keys) {
    return (
      <Panel title={title} description="Your builds run on your own model account.">
        {error ? <Alert>{error}</Alert> : <div className="flex justify-center py-6"><Spinner /></div>}
      </Panel>
    );
  }
  if (keys.source === "server") {
    return (
      <Panel title={title} description="This server pays for the model calls with its own key, so there is nothing to set here." >
        <p className="text-sm text-steel-300">Ask the person who runs this server to switch LLM_KEY_SOURCE to user if everyone should bring their own key.</p>
      </Panel>
    );
  }

  const saved = (next: ModelKeys) => {
    setKeys(next);
    setEditing(null);
  };

  return (
    <Panel
      title={title}
      description="Bring your own key: the crew calls the model with your account, so you choose the provider and your quota is yours alone."
      className={clsx(!keys.main && !keys.usingServerKey && "ring-1 ring-molten/30")}
    >
      <div className="space-y-5">
        {keys.usingServerKey && !keys.main && (
          <Alert kind="info">Builds use this server&apos;s shared key for now. Add your own to use your provider and quota.</Alert>
        )}
        {keys.main && editing !== "main" ? (
          <SavedKey slot="main" saved={keys.main} onRemove={() => remove("main")} onChange={() => setEditing("main")} />
        ) : (
          <ModelKeyForm keys={keys} current={keys.main} onSaved={saved} onCancel={keys.main ? () => setEditing(null) : undefined} />
        )}

        {keys.main && (
          <div className="border-t hairline pt-5">
            <p className="text-sm font-medium text-steel-100">Planning model <span className="font-normal text-steel-400">(optional)</span></p>
            <p className="mt-1 text-sm text-steel-400">A fast model, like Groq, can plan the app while your main model writes the code. If it fails, the main model plans instead.</p>
            <div className="mt-4">
              {keys.planning && editing !== "planning" ? (
                <SavedKey slot="planning" saved={keys.planning} onRemove={() => remove("planning")} onChange={() => setEditing("planning")} />
              ) : editing === "planning" ? (
                <ModelKeyForm keys={keys} slot="planning" current={keys.planning} onSaved={saved} onCancel={() => setEditing(null)} />
              ) : (
                <Button variant="steel" size="sm" onClick={() => setEditing("planning")}><Plus className="h-4 w-4" /> Add a planning model</Button>
              )}
            </div>
          </div>
        )}
      </div>
    </Panel>
  );
}

/** New app: asks for a key before the first build, then gets out of the way. */
export function KeyGate({ keys, onSaved }: { keys: ModelKeys; onSaved: (next: ModelKeys) => void }) {
  return (
    <motion.section initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="heat-border rounded-3xl">
      <div className="rounded-3xl bg-steel-850 p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-molten/10 text-molten"><KeyRound className="h-5 w-5" /></span>
          <div>
            <h2 className="text-xl font-medium tracking-[-0.03em]">First, connect your model</h2>
            <p className="mt-1 text-sm text-steel-300">
              The crew works with your own API key. Gemini, Groq and NVIDIA give free keys in a minute. You only do this once.
            </p>
          </div>
        </div>
        <div className="mt-6">
          <ModelKeyForm keys={keys} onSaved={onSaved} />
        </div>
      </div>
    </motion.section>
  );
}
