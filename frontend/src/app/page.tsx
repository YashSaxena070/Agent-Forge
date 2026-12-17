import { ArrowRight, KeyRound, LockKeyhole, RotateCcw, ScrollText, ShieldCheck, Undo2, X } from "lucide-react";
import Link from "next/link";
import { Wordmark } from "@/components/brand";
import { Spotlight } from "@/components/spotlight";
import { ApprovalPreview } from "@/components/landing/approval-preview";
import { DotWordmark } from "@/components/landing/dot-wordmark";
import { Faq, type Question } from "@/components/landing/faq";
import { ForgeDemo } from "@/components/landing/forge-demo";
import { Hero } from "@/components/landing/hero";
import { LandingNav } from "@/components/landing/landing-nav";
import { Marquee } from "@/components/landing/marquee";
import { Pipeline } from "@/components/landing/pipeline";
import { AGENT_ICON, PixelIcon } from "@/components/landing/pixel-icon";
import { ScrollEffects } from "@/components/landing/scroll-effects";
import { SmoothScroll } from "@/components/landing/smooth-scroll";
import { AGENTS, CREW } from "@/lib/agents";

const H2 = "display text-[clamp(2.1rem,4.4vw,3.9rem)]";

const GUARANTEES = [
  { icon: LockKeyhole, title: "Sealed test runs", body: "Generated tests run in throwaway containers with no network and capped CPU, memory and processes." },
  { icon: ShieldCheck, title: "Hardened by default", body: "Dockerfiles, server config and security headers come from templates the model cannot overwrite." },
  { icon: KeyRound, title: "Encrypted deploy keys", body: "Server certificates are encrypted with AES-256-GCM and only read at the moment of deployment." },
  { icon: Undo2, title: "Automatic rollback", body: "If a new release fails its health check, the previous version is started again." },
  { icon: ScrollText, title: "Tamper-evident audit log", body: "Logins, 2FA changes and every credential read are recorded in a hash-chained log." },
  { icon: RotateCcw, title: "Survives restarts", body: "Every step is checkpointed. A crashed or rate-limited run picks up where it stopped." },
];

const STATS = [
  { value: 7, label: "agents in the crew" },
  { value: 9, label: "stations on the line" },
  { value: 3, label: "automatic fix rounds" },
  { value: 0, label: "network access in tests" },
];

const PROVIDERS = ["Google Gemini", "Groq", "NVIDIA Nemotron", "Ollama", "OpenRouter", "OpenAI", "Anthropic"];
const STACKS = ["Static sites", "Node.js and Express", "FastAPI and SQLite", "Docker on this machine", "Your own server over TLS", "Health checks", "Automatic rollback"];

const MODEL_NOTES = [
  { title: "Free to start", body: "Gemini, Groq, NVIDIA and OpenRouter give out free API keys, and Ollama runs models on your own computer." },
  { title: "Two models at once", body: "A fast model can do the planning and design while a stronger one writes the code." },
  { title: "Fails over on its own", body: "When a model is rate-limited or stops answering, the run moves on to the next model in your list." },
];

const FAQ: Question[] = [
  {
    q: "What can it build?",
    a: "Small web apps: a static site, a Node.js app with Express, or a FastAPI app with a SQLite database. Think landing pages, menus, booking forms, dashboards and simple tools.",
  },
  {
    q: "Do I need a paid AI model?",
    a: "No. It works with free API keys from Google Gemini, Groq, NVIDIA and OpenRouter, or with Ollama on your own computer. OpenAI and Anthropic work too.",
  },
  {
    q: "Where does my app run?",
    a: "In Docker, on the machine AgentForge runs on, or on your own server over a TLS-secured Docker connection. Every deploy waits for a health check and rolls back if it fails.",
  },
  {
    q: "Can I change what the crew made?",
    a: "Yes. Before you approve, describe what to change in plain words and the crew goes back to work. You can also keep the source and take it anywhere.",
  },
  {
    q: "Is the generated code safe to run?",
    a: "Tests run in sealed containers with no network. A security agent scans for leaked secrets, injection and unsafe browser code, and serious findings block the release. Containers run as a non-root user.",
  },
  {
    q: "Is it self-hosted?",
    a: "Yes: your code, your servers, your keys. AgentForge runs with Docker Compose and keeps its data in your own Postgres database, hosted or local.",
  },
];

export default function Landing() {
  return (
    <SmoothScroll>
      <div className="relative overflow-x-clip bg-steel-950">
        <LandingNav />
        <main>
          <Hero />

          {/* the idea */}
          <section id="idea" className="relative mx-auto max-w-6xl px-5 pb-32 pt-16 sm:px-8 sm:pb-44 sm:pt-24">
            <p className="eyebrow">[01] the idea</p>
            <p data-scrub-words className="mt-8 text-[clamp(1.75rem,3.7vw,3.35rem)] leading-[1.13] tracking-[-0.045em] text-steel-100">
              You write one sentence. A planner turns it into a spec, an architect picks the stack, a developer writes the code
              and QA tests it in a sealed sandbox. Security scans it, a reviewer scores it, DevOps packages it. Then it waits
              for you.
            </p>
          </section>

          {/* demo */}
          <section id="demo" className="relative px-5 pb-36 sm:px-8">
            <div aria-hidden className="pointer-events-none absolute inset-x-0 top-1/3 h-[70%] bg-[radial-gradient(45%_50%_at_50%_50%,rgba(124,92,255,0.2),transparent_70%)]" />
            <div className="relative mx-auto max-w-6xl">
              <div className="text-center">
                <p className="eyebrow">[02] see it in action</p>
                <h2 data-split className={`${H2} mx-auto mt-4 max-w-3xl`}>
                  From one sentence to a live app
                </h2>
                <p data-reveal className="mx-auto mt-5 max-w-xl text-steel-400">
                  A replay of a typical run: the crew plans, builds and tests, fixes what fails, and waits for your approval before it deploys.
                </p>
              </div>
              <div className="mt-16 [perspective:1800px]">
                <div
                  data-tilt
                  className="mx-auto max-w-5xl origin-top overflow-hidden rounded-[28px] border border-white/10 bg-steel-900/90 shadow-[0_60px_140px_-50px_rgba(124,92,255,0.55)] backdrop-blur"
                >
                  <div className="flex items-center gap-2 border-b border-white/[0.07] px-5 py-3.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-white/15" />
                    <span className="h-2.5 w-2.5 rounded-full bg-white/15" />
                    <span className="h-2.5 w-2.5 rounded-full bg-white/15" />
                    <span className="mx-auto rounded-full border border-white/[0.07] bg-black/40 px-4 py-1 font-mono text-[11px] text-steel-400">
                      agentforge / apps / new
                    </span>
                    <span className="w-[42px]" />
                  </div>
                  <ForgeDemo />
                </div>
              </div>
            </div>
          </section>

          <Pipeline />

          {/* the crew */}
          <section id="crew" className="relative border-t hairline px-5 py-32 sm:px-8">
            <div className="mx-auto max-w-7xl">
              <div className="grid gap-8 lg:grid-cols-12 lg:items-end">
                <div className="lg:col-span-7">
                  <p className="eyebrow">[04] the crew</p>
                  <h2 data-split className={`${H2} mt-4`}>
                    Seven specialists. <span className="text-steel-400">You have the final say.</span>
                  </h2>
                </div>
                <p data-reveal className="text-steel-400 lg:col-span-5">
                  Each agent does one job and hands its work to the next. A fast model can plan while a stronger one writes the
                  code, and when a model stops answering, the next one in line takes over.
                </p>
              </div>
              <ul className="mt-16 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {[...CREW, "user"].map((id, i) => {
                  const a = AGENTS[id];
                  const you = id === "user";
                  return (
                    <li
                      key={id}
                      data-reveal
                      className={`group relative overflow-hidden rounded-3xl border p-6 transition-colors duration-500 ${
                        you ? "border-molten/30 bg-spark/[0.08]" : "border-white/[0.08] bg-white/[0.02] hover:border-white/20 hover:bg-white/[0.04]"
                      }`}
                    >
                      <div className="flex items-start justify-between">
                        <span className={you ? "text-molten" : "text-steel-300 transition-colors duration-500 group-hover:text-molten"}>
                          <PixelIcon name={AGENT_ICON[id]} size={50} ripple />
                        </span>
                        <span className="font-mono text-[11px] text-steel-500">{String(i + 1).padStart(2, "0")}</span>
                      </div>
                      <h3 className="mt-10 text-xl font-medium tracking-[-0.03em]">{a.name}</h3>
                      <p className="mt-2 text-sm leading-relaxed text-steel-400">{a.role}</p>
                      <div aria-hidden className="pointer-events-none absolute -right-12 -top-12 h-40 w-40 rounded-full bg-spark/0 blur-3xl transition-colors duration-700 group-hover:bg-spark/25" />
                    </li>
                  );
                })}
              </ul>
            </div>
          </section>

          {/* approval */}
          <section id="approval" className="relative overflow-hidden border-t hairline px-5 py-32 sm:px-8">
            <div aria-hidden className="pointer-events-none absolute -right-40 top-1/4 h-[520px] w-[520px] rounded-full bg-spark/10 blur-[120px]" />
            <div className="relative mx-auto grid max-w-7xl items-center gap-16 lg:grid-cols-2">
              <div>
                <p className="eyebrow">[05] your approval</p>
                <h2 data-split className={`${H2} mt-4`}>
                  Nothing ships until you say so
                </h2>
                <p data-reveal className="mt-6 max-w-lg text-lg leading-relaxed text-steel-400">
                  When the crew is done you get the test results, the security report, the review score and every file. Deploy
                  it to this machine or your own server, or describe what to change and the crew goes back to work.
                </p>
                <ul data-reveal className="mt-10 space-y-3 font-mono text-[13px] text-steel-300">
                  {["approve and deploy", "request changes in plain words", "keep the source"].map((t) => (
                    <li key={t} className="flex items-center gap-3">
                      <span className="h-1.5 w-1.5 rounded-[2px] bg-molten shadow-[0_0_10px_rgba(180,160,255,0.9)]" /> {t}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="[perspective:1400px]">
                <div data-tilt>
                  <ApprovalPreview />
                </div>
              </div>
            </div>
          </section>

          {/* security */}
          <section id="security" className="relative border-t hairline px-5 py-32 sm:px-8">
            <div className="mx-auto max-w-7xl">
              <p className="eyebrow">[06] security</p>
              <h2 data-split className={`${H2} mt-4 max-w-3xl`}>
                Built like production software
              </h2>
              <div className="mt-16 grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                {GUARANTEES.map((g, i) => (
                  <div key={g.title} data-reveal>
                    <Spotlight className="h-full">
                      <div className="flex h-full flex-col p-7">
                        <span className="grid h-11 w-11 place-items-center rounded-2xl border border-white/10 bg-white/[0.03] text-molten">
                          <g.icon className="h-5 w-5" />
                        </span>
                        <h3 className="mt-8 text-xl font-medium tracking-[-0.03em]">{g.title}</h3>
                        <p className="mt-2 max-w-md text-steel-400">{g.body}</p>
                        {i === 0 && (
                          <div aria-hidden className="mt-8 flex flex-wrap items-center gap-3 font-mono text-[11px] text-steel-400">
                            <span className="rounded-xl border border-white/10 bg-dots px-3 py-2 text-steel-200">tests</span>
                            <span className="h-px w-10 bg-white/20" />
                            <span className="rounded-xl border border-white/10 bg-dots px-3 py-2 text-steel-200">sandbox</span>
                            <span className="h-px w-12 bg-[repeating-linear-gradient(90deg,#44444e_0_4px,transparent_4px_8px)]" />
                            <span className="inline-flex items-center gap-1.5 rounded-xl border border-heat/30 bg-heat/10 px-3 py-2 text-[#ff9fb4]">
                              <X className="h-3 w-3" /> network
                            </span>
                          </div>
                        )}
                      </div>
                    </Spotlight>
                  </div>
                ))}
              </div>
            </div>
          </section>

          {/* numbers */}
          <section className="border-y hairline">
            <dl className="mx-auto grid max-w-7xl grid-cols-2 lg:grid-cols-4">
              {STATS.map((s, i) => (
                <div
                  key={s.label}
                  className={`flex flex-col-reverse px-6 py-14 sm:px-8 ${i % 2 === 1 ? "border-l hairline" : ""} ${i > 1 ? "border-t hairline lg:border-t-0" : ""} ${i === 2 ? "lg:border-l" : ""}`}
                >
                  <dt className="mt-4 font-mono text-[11.5px] uppercase tracking-[0.14em] text-steel-400">{s.label}</dt>
                  <dd className="text-[clamp(3.4rem,7vw,6rem)] font-light leading-none tracking-[-0.06em] text-steel-100">
                    <span data-count={s.value}>{s.value}</span>
                  </dd>
                </div>
              ))}
            </dl>
          </section>

          {/* models */}
          <section id="models" className="relative overflow-hidden py-32">
            <div className="mx-auto max-w-7xl px-5 sm:px-8">
              <p className="eyebrow">[07] models</p>
              <h2 data-split className={`${H2} mt-4 max-w-3xl`}>
                Bring any model. <span className="text-steel-400">Start with a free one.</span>
              </h2>
            </div>
            <div className="mt-16 space-y-3 text-[clamp(2rem,5.2vw,4.6rem)] font-light leading-[1.15] tracking-[-0.05em]">
              <Marquee items={PROVIDERS} className="text-steel-100" />
              <Marquee items={STACKS} reverse className="text-steel-500" />
            </div>
            <div className="mx-auto mt-20 grid max-w-7xl gap-3 px-5 sm:px-8 md:grid-cols-3">
              {MODEL_NOTES.map((n) => (
                <div key={n.title} data-reveal className="rounded-3xl border border-white/[0.08] bg-white/[0.02] p-7">
                  <h3 className="text-lg font-medium tracking-[-0.02em]">{n.title}</h3>
                  <p className="mt-2 text-[15px] leading-relaxed text-steel-400">{n.body}</p>
                </div>
              ))}
            </div>
          </section>

          {/* questions */}
          <section id="faq" className="border-t hairline px-5 py-32 sm:px-8">
            <div className="mx-auto grid max-w-7xl gap-12 lg:grid-cols-12">
              <div className="lg:col-span-4">
                <p className="eyebrow">[08] questions</p>
                <h2 data-split className={`${H2} mt-4`}>
                  Good to know
                </h2>
              </div>
              <div className="lg:col-span-8">
                <Faq items={FAQ} />
              </div>
            </div>
          </section>

          {/* closing */}
          <section className="relative overflow-hidden border-t hairline pt-32">
            <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-[75%] bg-[radial-gradient(50%_60%_at_50%_100%,rgba(124,92,255,0.28),transparent_70%)]" />
            <div className="relative mx-auto max-w-4xl px-5 text-center">
              <p className="eyebrow">[ your turn ]</p>
              <h2 data-split className="display mt-5 text-[clamp(2.5rem,6vw,5.2rem)]">
                What should the crew build first?
              </h2>
              <div data-reveal className="mt-10 flex flex-wrap justify-center gap-3">
                <Link
                  href="/register"
                  className="group inline-flex h-12 items-center gap-2 rounded-full bg-white px-6 text-[15px] font-medium text-steel-950 shadow-pill transition hover:bg-whitehot"
                >
                  Create a free account
                  <ArrowRight className="h-4 w-4 transition-transform duration-300 group-hover:translate-x-0.5" />
                </Link>
                <Link
                  href="/login"
                  className="inline-flex h-12 items-center rounded-full border border-white/10 bg-white/[0.03] px-6 text-[15px] text-steel-200 transition hover:border-white/25 hover:text-steel-100"
                >
                  Sign in
                </Link>
              </div>
            </div>
            <div className="relative mx-auto mt-24 max-w-[1400px] px-3">
              <DotWordmark />
            </div>
            <footer className="relative border-t hairline">
              <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-8 text-[13px] text-steel-500 sm:px-8">
                <Wordmark />
                <span>Self-hosted. Your code, your servers, your keys.</span>
              </div>
            </footer>
          </section>
        </main>
        <ScrollEffects />
      </div>
    </SmoothScroll>
  );
}
