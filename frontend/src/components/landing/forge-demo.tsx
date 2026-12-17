"use client";

import clsx from "clsx";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ExternalLink } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ForgeLine, type LineState } from "@/components/forge-line";
import { AGENTS } from "@/lib/agents";

interface Script {
  prompt: string;
  host: string;
  logs: Record<string, [string, string][]>; // stage key -> [agent, message][]
}

const SCRIPTS: Script[] = [
  {
    prompt: "A website for Leaf & Kettle, a tea cafe in Bangalore, with a menu, our story and opening hours",
    host: "localhost:8104",
    logs: {
      plan: [["planner", "4 pages and 7 acceptance criteria"]],
      design: [["architect", "Static site served by nginx, 6 files"]],
      code: [["developer", "Wrote home, menu, story and contact pages"]],
      test: [
        ["qa", "12 of 13 tests pass: the menu links to /specials, which doesn't exist"],
        ["developer", "Removed the broken link from menu.html"],
        ["qa", "13 of 13 tests pass"],
      ],
      secure: [["security", "No blocking findings"]],
      review: [["reviewer", "Scored 8/10 and approved"]],
      package: [["devops", "Container ready, runs as a non-root user"]],
    },
  },
  {
    prompt: "A booking page for Fade Street barbers that saves appointments and lists today's bookings",
    host: "localhost:8105",
    logs: {
      plan: [["planner", "3 pages, bookings stored in a database"]],
      design: [["architect", "FastAPI app with SQLite, 7 files"]],
      code: [["developer", "Wrote the booking form, confirmation and admin list"]],
      test: [
        ["qa", "9 of 11 pass: past dates are accepted"],
        ["developer", "Added date validation to the booking form"],
        ["qa", "11 of 11 tests pass"],
      ],
      secure: [["security", "Parameterised SQL everywhere, no findings"]],
      review: [["reviewer", "Scored 9/10 and approved"]],
      package: [["devops", "Health check on /health, data kept in a volume"]],
    },
  },
];

const STEP_KEYS = ["plan", "design", "code", "test", "secure", "review", "package", "approve", "deploy"];

interface Line { id: number; agent: string; text: string }

export function ForgeDemo() {
  const reduce = useReducedMotion();
  const [scriptIdx, setScriptIdx] = useState(0);
  const [typed, setTyped] = useState("");
  const [active, setActive] = useState(-1);
  const [state, setState] = useState<LineState>("idle");
  const [fixing, setFixing] = useState(false);
  const [lines, setLines] = useState<Line[]>([]);
  const [live, setLive] = useState(false);
  const idRef = useRef(0);

  useEffect(() => {
    const script = SCRIPTS[scriptIdx];
    if (reduce) {
      setTyped(script.prompt);
      setActive(8);
      setState("done");
      setLive(true);
      setLines([{ id: 1, agent: "reviewer", text: "Scored 8/10 and approved" }]);
      return;
    }
    let cancelled = false;
    const timers: ReturnType<typeof setTimeout>[] = [];
    const wait = (ms: number) => new Promise<void>((r) => timers.push(setTimeout(r, ms)));
    const log = (agent: string, text: string) =>
      setLines((prev) => [...prev, { id: ++idRef.current, agent, text }].slice(-4));

    (async () => {
      setTyped("");
      setActive(-1);
      setState("idle");
      setFixing(false);
      setLines([]);
      setLive(false);
      for (let i = 1; i <= script.prompt.length; i++) {
        if (cancelled) return;
        setTyped(script.prompt.slice(0, i));
        await wait(22);
      }
      await wait(500);
      for (let s = 0; s < STEP_KEYS.length; s++) {
        if (cancelled) return;
        const key = STEP_KEYS[s];
        setActive(s);
        if (key === "approve") {
          setState("waiting");
          log("user", "Release ready. Waiting for your approval");
          await wait(1800);
          log("user", "Approved for deployment");
          await wait(500);
          continue;
        }
        setState("running");
        const entries = script.logs[key] ?? [];
        if (key === "deploy") {
          await wait(1100);
          setState("done");
          setLive(true);
          log("devops", `Live at http://${script.host}`);
          continue;
        }
        for (let e = 0; e < entries.length; e++) {
          await wait(e === 0 ? 700 : 900);
          if (cancelled) return;
          const [agent, text] = entries[e];
          if (key === "test" && e === 1) setFixing(true);
          if (key === "test" && e === 2) setFixing(false);
          log(agent, text);
        }
        await wait(450);
      }
      await wait(3200);
      if (!cancelled) setScriptIdx((i) => (i + 1) % SCRIPTS.length);
    })();
    return () => {
      cancelled = true;
      timers.forEach(clearTimeout);
    };
  }, [scriptIdx, reduce]);

  const script = SCRIPTS[scriptIdx];
  const caption = state === "waiting" ? "your turn" : state === "running" ? (fixing ? "repairing" : "working") : undefined;

  return (
    <div className="relative overflow-hidden p-5 sm:p-7">
      <div className="flex items-start gap-3 rounded-2xl border border-white/10 bg-black/50 px-4 py-3.5">
        <span className="mt-0.5 font-mono text-[12px] uppercase tracking-[0.14em] text-molten">you</span>
        <p className="min-h-[2.75rem] text-[15px] leading-snug text-steel-100">
          {typed}
          {typed.length < script.prompt.length && <span className="ml-0.5 inline-block h-4 w-[2px] translate-y-0.5 animate-pulse bg-molten" />}
        </p>
      </div>

      <ForgeLine active={active} state={state} fixing={fixing} size="md" caption={caption} />

      <ul className="mt-4 h-[148px] space-y-2 overflow-hidden" aria-live="off">
        <AnimatePresence initial={false}>
          {lines.map((l) => {
            const agent = AGENTS[l.agent] ?? AGENTS.system;
            const Icon = agent.icon;
            return (
              <motion.li
                key={l.id}
                layout
                initial={{ opacity: 0, x: -16, filter: "blur(4px)" }}
                animate={{ opacity: 1, x: 0, filter: "blur(0px)" }}
                exit={{ opacity: 0, height: 0 }}
                transition={{ type: "spring", stiffness: 300, damping: 30 }}
                className="flex items-center gap-2.5 text-sm"
              >
                <span className={clsx("grid h-6 w-6 shrink-0 place-items-center rounded-md", l.agent === "user" ? "bg-spark/20 text-molten" : "bg-white/[0.06] text-steel-200")}>
                  <Icon className="h-3.5 w-3.5" />
                </span>
                <span className="font-medium text-steel-100">{agent.name}</span>
                <span className="truncate text-steel-300">{l.text}</span>
              </motion.li>
            );
          })}
        </AnimatePresence>
      </ul>

      <AnimatePresence>
        {live && (
          <motion.div
            initial={{ opacity: 0, y: 12, backgroundColor: "rgba(124,92,255,0.25)", borderColor: "rgba(180,160,255,0.8)" }}
            animate={{ opacity: 1, y: 0, backgroundColor: "rgba(95,227,216,0.08)", borderColor: "rgba(95,227,216,0.45)" }}
            exit={{ opacity: 0 }}
            transition={{ duration: 1.4, ease: "easeOut" }}
            className="mt-3 flex items-center justify-between rounded-2xl border px-4 py-2.5 text-sm"
          >
            <span className="text-steel-200">
              <span className="font-medium text-quench">Live</span> at <span className="font-mono text-[13px] text-steel-100">http://{script.host}</span>
            </span>
            <ExternalLink className="h-4 w-4 text-quench" />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
