"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown, Cpu, Plus, Server, ShieldCheck, Trash2 } from "lucide-react";
import QRCode from "qrcode";
import { useCallback, useEffect, useState } from "react";
import { ModelKeysPanel } from "@/components/model-keys";
import { OtpInput } from "@/components/otp-input";
import { Alert, Button, Empty, Panel, TempPill } from "@/components/ui";
import { api } from "@/lib/api";
import type { DeployTarget, SystemInfo } from "@/lib/types";
import { useWorkspace } from "@/lib/workspace";

const EMPTY_TARGET = { name: "", dockerHost: "", publicHost: "", tlsCaCert: "", tlsClientCert: "", tlsClientKey: "", registryUrl: "", registryUsername: "", registryPassword: "" };

function DeployTargets() {
  const { org } = useWorkspace();
  const [targets, setTargets] = useState<DeployTarget[]>([]);
  const [form, setForm] = useState(EMPTY_TARGET);
  const [open, setOpen] = useState(false);
  const [guide, setGuide] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!org) return;
    setTargets(await api.backend<DeployTarget[]>(`/api/v1/organizations/${org.id}/deploy-targets`));
  }, [org]);

  useEffect(() => {
    void load().catch((e) => setError(e.message));
  }, [load]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!org) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.backend<DeployTarget>(`/api/v1/organizations/${org.id}/deploy-targets`, api.post(form));
      setForm(EMPTY_TARGET);
      setOpen(false);
      await load();
      const check = await api.engine<{ ok: boolean; error?: string; server_version?: string }>("/api/v1/deploy-targets/check", api.post({ targetId: created.id, organizationId: org.id }));
      setNotice(check.ok ? { ok: true, text: `Saved and connected to Docker ${check.server_version}.` } : { ok: false, text: `Saved, but the connection test failed: ${check.error}` });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    if (!org || !window.confirm("Delete this server? Its stored certificates are destroyed.")) return;
    await api.backend(`/api/v1/organizations/${org.id}/deploy-targets/${id}`, { method: "DELETE" });
    await load();
  }

  const field = (k: keyof typeof EMPTY_TARGET) => ({
    value: form[k],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value }),
  });

  return (
    <Panel
      title={<span className="flex items-center gap-2"><Server className="h-5 w-5 text-molten" /> Deploy servers</span>}
      description="Apps can always run on this machine. Add your own servers to deploy anywhere Docker runs."
      action={!open && <Button variant="steel" onClick={() => setOpen(true)}><Plus className="h-4 w-4" /> Add server</Button>}
    >
      <div className="space-y-5">
        {notice && <Alert kind={notice.ok ? "success" : "warning"}>{notice.text}</Alert>}
        {error && <Alert>{error}</Alert>}
        <AnimatePresence>
          {open && (
            <motion.form initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} onSubmit={save} className="overflow-hidden">
              <div className="space-y-4 rounded-2xl border border-steel-600 bg-steel-900/60 p-5">
                <button type="button" onClick={() => setGuide(!guide)} className="flex items-center gap-1.5 text-sm font-semibold text-molten">
                  <ChevronDown className={clsx("h-4 w-4 transition", guide && "rotate-180")} /> How do I get these certificates?
                </button>
                {guide && (
                  <div className="space-y-2 text-sm text-steel-300">
                    <p>On the server, follow Docker's guide "Protect the Docker daemon socket" to create a CA, a server certificate and a client certificate, then start Docker with TLS on port 2376:</p>
                    <pre className="code overflow-x-auto rounded-xl bg-steel-950 p-3 text-steel-200">dockerd --tlsverify --tlscacert=ca.pem --tlscert=server-cert.pem --tlskey=server-key.pem -H=0.0.0.0:2376</pre>
                    <p>Paste ca.pem, cert.pem and key.pem below. Allow port 2376 only from the machine running AgentForge.</p>
                  </div>
                )}
                <div className="grid gap-4 sm:grid-cols-2">
                  <div><label className="label">Name</label><input className="input" required placeholder="Production VPS" {...field("name")} /></div>
                  <div><label className="label">Docker host</label><input className="input font-mono" required placeholder="tcp://203.0.113.10:2376" {...field("dockerHost")} /></div>
                  <div className="sm:col-span-2"><label className="label">Public hostname for app links</label><input className="input" placeholder="apps.example.com (defaults to the Docker host)" {...field("publicHost")} /></div>
                </div>
                <div><label className="label">CA certificate (ca.pem)</label><textarea className="input code min-h-[80px]" required placeholder="-----BEGIN CERTIFICATE-----" {...field("tlsCaCert")} /></div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div><label className="label">Client certificate (cert.pem)</label><textarea className="input code min-h-[80px]" required placeholder="-----BEGIN CERTIFICATE-----" {...field("tlsClientCert")} /></div>
                  <div><label className="label">Client key (key.pem)</label><textarea className="input code min-h-[80px]" required placeholder="-----BEGIN PRIVATE KEY-----" autoComplete="off" {...field("tlsClientKey")} /></div>
                </div>
                <details className="text-sm">
                  <summary className="cursor-pointer text-steel-300">Optional: push images to a registry</summary>
                  <div className="mt-3 grid gap-3 sm:grid-cols-3">
                    <input className="input" placeholder="registry.example.com/team" {...field("registryUrl")} />
                    <input className="input" placeholder="Username" {...field("registryUsername")} />
                    <input className="input" type="password" placeholder="Password or token" autoComplete="new-password" {...field("registryPassword")} />
                  </div>
                </details>
                <div className="flex gap-2">
                  <Button type="submit" loading={busy}>Save and test</Button>
                  <Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
                </div>
              </div>
            </motion.form>
          )}
        </AnimatePresence>
        {targets.length === 0 ? (
          <Empty icon={<Server className="h-8 w-8 text-steel-500" />}>No servers yet. Deployments go to this machine.</Empty>
        ) : (
          <ul className="divide-y divide-steel-700/70">
            {targets.map((t, i) => (
              <motion.li key={t.id} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.05 }} className="flex items-center justify-between gap-4 py-3">
                <div className="flex items-center gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-steel-800 text-quench"><Server className="h-5 w-5" /></span>
                  <div>
                    <div className="font-semibold">{t.name}</div>
                    <div className="font-mono text-xs text-steel-400">{t.dockerHost}</div>
                  </div>
                </div>
                <Button variant="ghost" onClick={() => remove(t.id)} aria-label={`Delete ${t.name}`}><Trash2 className="h-4 w-4" /></Button>
              </motion.li>
            ))}
          </ul>
        )}
      </div>
    </Panel>
  );
}

function TwoFactor() {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [setup, setSetup] = useState<{ methodId: string; secret: string; qr: string } | null>(null);
  const [code, setCode] = useState("");
  const [backupCodes, setBackupCodes] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const s = await api.backend<{ enabled: boolean }>("/api/v1/mfa/status");
    setEnabled(s.enabled);
  }, []);
  useEffect(() => {
    void load().catch((e) => setError(e.message));
  }, [load]);

  async function start() {
    setError(null);
    try {
      const s = await api.backend<{ methodId: string; secret: string; otpauthUrl: string }>("/api/v1/mfa/totp/setup", api.post({}));
      setSetup({ methodId: s.methodId, secret: s.secret, qr: await QRCode.toDataURL(s.otpauthUrl, { margin: 1, width: 200, color: { dark: "#0b1220", light: "#e8ecf5" } }) });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start setup");
    }
  }

  async function confirm(e: React.FormEvent) {
    e.preventDefault();
    if (!setup) return;
    setBusy(true);
    setError(null);
    try {
      const r = await api.backend<{ backupCodes: string[] }>("/api/v1/mfa/totp/confirm", api.post({ methodId: setup.methodId, code }));
      setBackupCodes(r.backupCodes);
      setSetup(null);
      setCode("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That code didn't match. Try the newest one.");
    } finally {
      setBusy(false);
    }
  }

  async function disable(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.backend("/api/v1/mfa/disable", api.post({ code }));
      setCode("");
      setBackupCodes(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid code");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel
      title={<span className="flex items-center gap-2"><ShieldCheck className="h-5 w-5 text-molten" /> Two-step sign-in</span>}
      description="Protects your account and the server certificates stored in it."
      action={enabled !== null && <TempPill temp={enabled ? "quenched" : "cold"}>{enabled ? "On" : "Off"}</TempPill>}
    >
      <div className="space-y-5">
        {error && <Alert>{error}</Alert>}
        {backupCodes && (
          <Alert kind="warning">
            <p className="font-semibold">Save these backup codes now. Each works once, and you won't see them again.</p>
            <div className="mt-3 grid grid-cols-2 gap-2 font-mono text-sm sm:grid-cols-5">
              {backupCodes.map((c, i) => (
                <motion.span key={c} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }} className="rounded-lg bg-steel-950/60 px-2 py-1 text-center">
                  {c}
                </motion.span>
              ))}
            </div>
          </Alert>
        )}
        {enabled === null ? null : enabled ? (
          <form onSubmit={disable} className="max-w-sm space-y-3">
            <p className="text-steel-300">To turn it off, enter a current code from your app.</p>
            <OtpInput value={code} onChange={setCode} />
            <Button variant="danger" type="submit" loading={busy} disabled={code.length < 6}>Turn off two-step sign-in</Button>
          </form>
        ) : setup ? (
          <motion.form initial={{ opacity: 0 }} animate={{ opacity: 1 }} onSubmit={confirm} className="flex flex-wrap items-start gap-8">
            <motion.img initial={{ scale: 0.8, rotate: -4 }} animate={{ scale: 1, rotate: 0 }} src={setup.qr} alt="QR code for your authenticator app" className="rounded-2xl" width={200} height={200} />
            <div className="max-w-sm flex-1 space-y-4">
              <p className="text-steel-200">Scan the code with Google Authenticator, 1Password or Authy. Or type this key:</p>
              <p className="break-all rounded-xl bg-steel-950 px-3 py-2 font-mono text-sm text-molten">{setup.secret}</p>
              <OtpInput value={code} onChange={setCode} autoFocus />
              <Button type="submit" loading={busy} disabled={code.length < 6}>Confirm and turn on</Button>
            </div>
          </motion.form>
        ) : (
          <Button onClick={start}>Set up an authenticator app</Button>
        )}
      </div>
    </Panel>
  );
}

function EngineInfo() {
  const [info, setInfo] = useState<SystemInfo | null>(null);
  useEffect(() => {
    api.engine<SystemInfo>("/api/v1/system/info").then(setInfo).catch(() => undefined);
  }, []);
  if (!info) return null;
  const shared = info.llmKeySource !== "user"; // with bring-your-own-key the model is each user's own
  const rows = [
    ...(shared ? [["Shared model provider", info.llmProvider], ["Shared model", info.llmModel]] : []),
    ["Test sandbox", info.sandbox === "docker" ? "Docker (no network)" : "Local process"],
    ["Automatic fix rounds", String(info.maxFixIterations)],
    ["Deploy to this machine", info.allowLocalDeploy ? "Allowed" : "Disabled"],
  ];
  return (
    <Panel title={<span className="flex items-center gap-2"><Cpu className="h-5 w-5 text-molten" /> Agent engine</span>} description="Set these in the .env file on the server.">
      <dl className="grid gap-x-8 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
        {rows.map(([k, v]) => (
          <div key={k}>
            <dt className="text-sm text-steel-400">{k}</dt>
            <dd className="mt-0.5 font-semibold text-steel-100">{v}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}

export default function SettingsPage() {
  return (
    <div className="space-y-8">
      <h1 className="display text-5xl">Settings</h1>
      <ModelKeysPanel />
      <DeployTargets />
      <TwoFactor />
      <EngineInfo />
    </div>
  );
}
