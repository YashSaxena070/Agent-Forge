"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { FileCode2, FileJson, FileText, Folder, Lock } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Spinner } from "@/components/ui";
import { api } from "@/lib/api";

const TEMPLATE_FILES = /^(Dockerfile|\.dockerignore|nginx\.conf|requirements(-dev)?\.txt|tests\/(test_site|test_smoke|conftest)\.py|tests\/spec\.json|app\/(security|db)\.py|docker-compose\.yml|deploy\/k8s\.yaml|site\/404\.html)$/;

function iconFor(path: string) {
  if (path.endsWith(".json") || path.endsWith(".yml") || path.endsWith(".yaml")) return FileJson;
  if (path.endsWith(".md") || path.endsWith(".txt")) return FileText;
  return FileCode2;
}

export function FilesView({ runId, version }: { runId: string; version: number }) {
  const [files, setFiles] = useState<{ path: string; size: number }[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [content, setContent] = useState<string | null>(null);

  useEffect(() => {
    api.engine<{ path: string; size: number }[]>(`/api/v1/runs/${runId}/files`).then((f) => {
      setFiles(f);
      setSelected((s) => s ?? f.find((x) => x.path.endsWith("index.html"))?.path ?? f.find((x) => x.path.endsWith("main.py"))?.path ?? f[0]?.path ?? null);
    });
  }, [runId, version]);

  useEffect(() => {
    if (!selected) return;
    setContent(null);
    api
      .engine<{ content: string }>(`/api/v1/runs/${runId}/files/content?path=${encodeURIComponent(selected)}`)
      .then((r) => setContent(r.content))
      .catch((e) => setContent(`Could not load file: ${e.message}`));
  }, [runId, selected, version]);

  const groups = useMemo(() => {
    const g: Record<string, { path: string; size: number }[]> = {};
    for (const f of files ?? []) {
      const dir = f.path.includes("/") ? f.path.slice(0, f.path.lastIndexOf("/")) : "";
      (g[dir] ??= []).push(f);
    }
    return Object.entries(g).sort(([a], [b]) => a.localeCompare(b));
  }, [files]);

  if (!files) return <Spinner />;
  if (!files.length) return <p className="text-sm text-steel-300">The developer hasn't written any files yet.</p>;

  const lines = (content ?? "").split("\n");
  return (
    <div className="grid gap-4 md:grid-cols-[250px_1fr]">
      <div className="scrollbar-thin max-h-[600px] overflow-auto pr-1 text-sm">
        {groups.map(([dir, items]) => (
          <div key={dir || "root"} className="mb-2">
            {dir && (
              <div className="flex items-center gap-1.5 px-2 py-1 text-xs font-semibold text-steel-400">
                <Folder className="h-3.5 w-3.5" /> {dir}
              </div>
            )}
            {items.map((f) => {
              const Icon = TEMPLATE_FILES.test(f.path) ? Lock : iconFor(f.path);
              const name = f.path.slice(dir ? dir.length + 1 : 0);
              const active = selected === f.path;
              return (
                <button
                  key={f.path}
                  onClick={() => setSelected(f.path)}
                  title={TEMPLATE_FILES.test(f.path) ? "Platform template: hardened, the model cannot change it" : f.path}
                  className={clsx("relative flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left", dir && "pl-5", active ? "text-steel-100" : "text-steel-300 hover:bg-steel-800")}
                >
                  {active && <motion.span layoutId="file-active" className="absolute inset-0 rounded-lg border border-molten/40 bg-molten/10" />}
                  <Icon className={clsx("relative h-3.5 w-3.5 shrink-0", TEMPLATE_FILES.test(f.path) ? "text-steel-500" : "text-molten")} />
                  <span className="relative truncate font-mono text-[12px]">{name}</span>
                </button>
              );
            })}
          </div>
        ))}
      </div>
      <div className="overflow-hidden rounded-xl border border-steel-700 bg-steel-950">
        <div className="flex items-center justify-between border-b border-steel-700 px-4 py-2">
          <span className="font-mono text-xs text-steel-300">{selected}</span>
          {selected && TEMPLATE_FILES.test(selected) && <span className="flex items-center gap-1 text-xs text-steel-400"><Lock className="h-3 w-3" /> template</span>}
        </div>
        <AnimatePresence mode="wait">
          <motion.div key={selected ?? ""} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }} className="scrollbar-thin max-h-[560px] overflow-auto">
            {content === null ? (
              <div className="p-4"><Spinner /></div>
            ) : (
              <table className="code w-full">
                <tbody>
                  {lines.map((l, i) => (
                    <tr key={i} className="hover:bg-steel-850">
                      <td className="w-10 select-none pr-3 text-right align-top text-steel-600">{i + 1}</td>
                      <td className="whitespace-pre pr-4 text-steel-200">{l || " "}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}
