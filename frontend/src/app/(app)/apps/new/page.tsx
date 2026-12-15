"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { Briefcase, CalendarCheck, Coffee, Flame } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Embers } from "@/components/embers";
import { Alert, Button } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { AGENTS, CREW } from "@/lib/agents";
import type { Project, Run } from "@/lib/types";
import { useWorkspace } from "@/lib/workspace";

const EXAMPLES = [
  {
    icon: Coffee,
    name: "Leaf & Kettle tea cafe",
    blurb: "Static site with a menu and hours",
    prompt:
      "A website for 'Leaf & Kettle', a cosy tea cafe in Bangalore. Pages: home with a welcoming hero, a menu with teas (masala chai, green teas, herbal) and snacks with prices in rupees, an about page with our story, and a contact page with address, opening hours (8am to 9pm daily), phone and a map link. Warm, earthy colours.",
  },
  {
    icon: CalendarCheck,
    name: "Table bookings",
    blurb: "Form that saves to a database",
    prompt:
      "A small restaurant booking app: customers submit a reservation form (name, phone, date, time, party size 1 to 10), see a confirmation page, and the owner can view upcoming bookings on an /admin/bookings page. Store bookings in a database.",
  },
  {
    icon: Briefcase,
    name: "Developer portfolio",
    blurb: "One page, dark theme",
    prompt: "A one-page developer portfolio for Priya, a backend engineer: hero, skills, 3 project cards with links, and a contact section. Dark theme.",
  },
];

const TIPS = [
  ["Pages", "List the pages and what each one shows."],
  ["Real content", "Names, prices, hours and copy make it feel finished."],
  ["Data", "Say what should be saved, like bookings or messages."],
  ["Look", "A mood or a few colours is enough."],
];

function Assembling({ step }: { step: number }) {
  const messages = ["Creating the project", "Briefing the crew", "Lighting the forge"];
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="fixed inset-0 z-50 grid place-items-center bg-steel-950/90 backdrop-blur-md">
      <Embers density={90} />
      <div className="relative z-10 text-center">
        <div className="flex justify-center gap-3">
          {CREW.map((id, i) => {
            const Icon = AGENTS[id].icon;
            return (
              <motion.div
                key={id}
                initial={{ y: 60, opacity: 0, rotate: -12 }}
                animate={{ y: 0, opacity: 1, rotate: 0 }}
                transition={{ delay: 0.1 + i * 0.12, type: "spring", stiffness: 220, damping: 16 }}
                className="grid h-14 w-14 place-items-center rounded-2xl border border-molten/60 bg-steel-850 text-molten shadow-glow"
              >
                <Icon className="h-6 w-6" />
              </motion.div>
            );
          })}
        </div>
        <AnimatePresence mode="wait">
          <motion.p key={step} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} className="display mt-10 text-5xl uppercase">
            {messages[Math.min(step, messages.length - 1)]}
          </motion.p>
        </AnimatePresence>
      </div>
    </motion.div>
  );
}

function NewApp() {
  const router = useRouter();
  const params = useSearchParams();
  const { org } = useWorkspace();
  const [name, setName] = useState("");
  const [prompt, setPrompt] = useState("");
  const [focused, setFocused] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [step, setStep] = useState(-1);

  useEffect(() => {
    const idea = params.get("idea");
    if (idea) setPrompt(idea);
  }, [params]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!org) return;
    setError(null);
    setStep(0);
    try {
      const create = (projectName: string) =>
        api.backend<Project>(`/api/v1/organizations/${org.id}/projects`, api.post({ name: projectName, description: prompt.trim().slice(0, 1000) }));
      let project: Project;
      try {
        project = await create(name.trim());
      } catch (err) {
        if (!(err instanceof ApiError) || err.status !== 409) throw err;
        project = await create(`${name.trim().slice(0, 90)} ${Math.random().toString(36).slice(2, 6)}`);
      }
      setStep(1);
      const run = await api.engine<Run>("/api/v1/runs", api.post({ prompt: prompt.trim(), organizationId: org.id, projectId: project.id }));
      setStep(2);
      await new Promise((r) => setTimeout(r, 900));
      router.push(`/runs/${run.id}`);
    } catch (err) {
      setStep(-1);
      setError(err instanceof Error ? err.message : "Could not start the build");
    }
  }

  return (
    <>
      <AnimatePresence>{step >= 0 && <Assembling step={step} />}</AnimatePresence>
      <div className="grid gap-10 lg:grid-cols-[1fr_280px]">
        <div>
          <h1 className="display text-6xl uppercase">What are we building?</h1>
          <p className="mt-3 max-w-xl text-steel-300">
            Describe it like you would to a freelancer. The crew plans it, builds it, tests it and asks you before anything goes live.
          </p>

          <form onSubmit={submit} className="mt-8 space-y-6">
            {error && <Alert>{error}</Alert>}
            <div className={clsx("heat-border rounded-3xl transition", !focused && "is-idle")}>
              <div className="rounded-3xl bg-steel-850 p-5 sm:p-6">
                <label htmlFor="name" className="sr-only">App name</label>
                <input
                  id="name"
                  required
                  minLength={2}
                  maxLength={100}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  onFocus={() => setFocused(true)}
                  onBlur={() => setFocused(false)}
                  placeholder="Name your app"
                  className="w-full bg-transparent font-display text-4xl font-bold text-steel-100 outline-none placeholder:text-steel-500"
                />
                <label htmlFor="prompt" className="sr-only">Description</label>
                <textarea
                  id="prompt"
                  required
                  minLength={10}
                  maxLength={4000}
                  rows={7}
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  onFocus={() => setFocused(true)}
                  onBlur={() => setFocused(false)}
                  placeholder="A website for my tea cafe with a menu, opening hours and a contact page..."
                  className="mt-4 w-full resize-none bg-transparent text-[16px] leading-relaxed text-steel-100 outline-none placeholder:text-steel-500"
                />
                <div className="flex items-center justify-between border-t hairline pt-4">
                  <span className={clsx("text-xs", prompt.length > 3800 ? "text-molten" : "text-steel-400")}>{prompt.length} / 4000</span>
                  <Button type="submit" size="lg" disabled={!name.trim() || prompt.trim().length < 10}>
                    <Flame className="h-4 w-4" /> Build it
                  </Button>
                </div>
              </div>
            </div>
          </form>

          <h2 className="mt-12 font-display text-2xl font-bold">Or start from an example</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            {EXAMPLES.map((ex) => (
              <motion.button
                key={ex.name}
                type="button"
                whileHover={{ y: -3 }}
                whileTap={{ scale: 0.98 }}
                onClick={() => {
                  setName(ex.name);
                  setPrompt(ex.prompt);
                  document.getElementById("prompt")?.focus();
                }}
                className="rounded-2xl border border-steel-700 bg-steel-850/70 p-4 text-left transition hover:border-molten/60"
              >
                <ex.icon className="h-5 w-5 text-molten" />
                <div className="mt-3 font-semibold">{ex.name}</div>
                <div className="text-sm text-steel-400">{ex.blurb}</div>
              </motion.button>
            ))}
          </div>
        </div>

        <aside className="lg:pt-24">
          <h2 className="font-display text-xl font-bold">A good brief has</h2>
          <dl className="mt-4 space-y-4">
            {TIPS.map(([t, d]) => (
              <div key={t} className="border-l-2 border-steel-600 pl-4">
                <dt className="font-semibold text-steel-100">{t}</dt>
                <dd className="text-sm text-steel-300">{d}</dd>
              </div>
            ))}
          </dl>
        </aside>
      </div>
    </>
  );
}

export default function NewAppPage() {
  return (
    <Suspense>
      <NewApp />
    </Suspense>
  );
}
