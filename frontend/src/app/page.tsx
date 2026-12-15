import { Cpu, KeyRound, LockKeyhole, RotateCcw, ScrollText, ShieldCheck, Undo2 } from "lucide-react";
import Link from "next/link";
import { Wordmark } from "@/components/brand";
import { Embers } from "@/components/embers";
import { CoolingHeadline } from "@/components/landing/cooling-headline";
import { ForgeDemo } from "@/components/landing/forge-demo";
import { Reveal } from "@/components/landing/reveal";
import { ApprovalPreview } from "@/components/landing/approval-preview";
import { AGENTS, STAGES } from "@/lib/agents";

const STEP_COPY: Record<string, string> = {
  plan: "Reads your description and writes a spec: pages, features and acceptance criteria a test can check.",
  design: "Picks the simplest stack that fits, a static site or a FastAPI app with a database, and plans every file.",
  code: "Writes real content and code into a vetted template it cannot weaken.",
  test: "Tests run in a sealed container with no network. Every failure goes back to the developer to fix, up to three rounds.",
  secure: "Static checks for leaked secrets, SQL injection, eval and unsafe browser code. Serious findings block the release.",
  review: "A final review scores the release against the spec. A weak score buys one more improvement round.",
  package: "A hardened container that runs as a non-root user, plus a CI workflow and a Kubernetes manifest.",
  approve: "Nothing ships until you look. Deploy it, ask for changes in plain words, or keep the source.",
  deploy: "Builds on your Docker host, waits for the health check, and puts the old version back if the new one fails.",
};

const GUARANTEES = [
  { icon: LockKeyhole, title: "Sealed test runs", body: "Generated tests run in throwaway containers with no network and capped CPU, memory and processes." },
  { icon: ShieldCheck, title: "Hardened by default", body: "Dockerfiles, server config and security headers come from templates the model cannot overwrite." },
  { icon: KeyRound, title: "Encrypted deploy keys", body: "Server certificates are encrypted with AES-256-GCM and only read at the moment of deployment." },
  { icon: Undo2, title: "Automatic rollback", body: "If a new release fails its health check, the previous version is started again." },
  { icon: ScrollText, title: "Tamper-evident audit log", body: "Logins, 2FA changes and every credential read are recorded in a hash-chained log." },
  { icon: RotateCcw, title: "Survives restarts", body: "Every step is checkpointed. A crashed or rate-limited run resumes where it stopped." },
];

const PROVIDERS = [
  { name: "Google Gemini", note: "free API key" },
  { name: "Groq", note: "free API key" },
  { name: "Ollama", note: "runs on your machine" },
  { name: "OpenRouter", note: "free models" },
  { name: "OpenAI", note: "paid" },
  { name: "Anthropic", note: "paid" },
];

export default function Landing() {
  return (
    <div className="relative overflow-x-clip">
      <header className="relative z-20 mx-auto flex max-w-7xl items-center justify-between px-5 py-5 sm:px-8">
        <Wordmark />
        <nav className="flex items-center gap-2">
          <Link href="/login" className="rounded-xl px-4 py-2 text-sm font-semibold text-steel-200 transition hover:bg-steel-800 hover:text-steel-100">
            Sign in
          </Link>
          <Link href="/register" className="rounded-xl bg-molten px-4 py-2 text-sm font-semibold text-steel-950 shadow-glow transition hover:brightness-110">
            Start building
          </Link>
        </nav>
      </header>

      {/* hero */}
      <section className="relative">
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-[70%] bg-[radial-gradient(60%_60%_at_50%_100%,rgba(255,138,61,0.18),transparent_70%)]" />
        <Embers density={70} className="pointer-events-none absolute inset-0 h-full w-full [mask-image:linear-gradient(to_top,black_25%,transparent_80%)]" />
        <div className="relative z-10 mx-auto grid max-w-7xl items-center gap-12 px-5 pb-24 pt-10 sm:px-8 lg:grid-cols-12 lg:pt-16">
          <div className="min-w-0 lg:col-span-5">
            <CoolingHeadline
              lines={["Describe it.", "The crew builds it.", "You ship it."]}
              className="display text-[clamp(3.4rem,8vw,6.6rem)] uppercase"
            />
            <p className="mt-7 max-w-[34rem] text-lg leading-relaxed text-steel-200">
              Seven AI agents plan your app, write the code and the tests, fix what fails, check it for security
              problems and review it. Then it waits for your approval and deploys to Docker.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link href="/register" className="group relative inline-flex h-12 items-center overflow-hidden rounded-xl bg-molten px-6 font-semibold text-steel-950 shadow-glow transition hover:brightness-110">
                <span className="absolute inset-y-0 -left-1/2 w-1/3 -skew-x-12 bg-white/50 opacity-0 blur-md transition-all duration-700 group-hover:left-[120%] group-hover:opacity-100" />
                <span className="relative">Build your first app</span>
              </Link>
              <Link href="/login" className="inline-flex h-12 items-center rounded-xl border border-steel-600 px-6 font-semibold text-steel-100 transition hover:border-steel-400 hover:bg-steel-800">
                I have an account
              </Link>
            </div>
            <p className="mt-6 flex items-center gap-2 text-sm text-steel-300">
              <Cpu className="h-4 w-4 text-quench" /> Works with free models: Gemini, Groq, or Ollama on your own PC.
            </p>
          </div>
          <div className="min-w-0 lg:col-span-7">
            <ForgeDemo />
          </div>
        </div>
      </section>

      {/* the sequence */}
      <section className="relative border-t hairline bg-steel-950/40">
        <div className="mx-auto grid max-w-7xl gap-12 px-5 py-24 sm:px-8 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <div className="lg:sticky lg:top-24">
              <h2 className="display text-5xl uppercase sm:text-6xl">How a release is made</h2>
              <p className="mt-5 max-w-sm text-steel-300">
                Nine stations, one track. Work only moves forward when a gate passes, and the last gate is you.
              </p>
            </div>
          </div>
          <ol className="space-y-3 lg:col-span-8">
            {STAGES.map((s, i) => {
              const agent = AGENTS[s.agent];
              const Icon = s.icon;
              return (
                <Reveal key={s.key} delay={i * 0.03}>
                  <li className="group grid grid-cols-[3.5rem_1fr] gap-4 rounded-2xl border border-transparent p-4 transition hover:border-steel-700 hover:bg-steel-850/60">
                    <span className="font-display text-5xl font-extrabold leading-none text-steel-600 transition group-hover:text-molten">{i + 1}</span>
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Icon className="h-4 w-4 text-molten" />
                        <h3 className="font-display text-2xl font-bold">{s.label}</h3>
                        <span className="text-sm text-steel-400">{agent.name === "You" ? "by you" : `${agent.name} agent`}</span>
                      </div>
                      <p className="mt-1 max-w-2xl text-steel-300">{STEP_COPY[s.key]}</p>
                    </div>
                  </li>
                </Reveal>
              );
            })}
          </ol>
        </div>
      </section>

      {/* approval */}
      <section className="mx-auto grid max-w-7xl items-center gap-12 px-5 py-24 sm:px-8 lg:grid-cols-2">
        <Reveal>
          <h2 className="display text-5xl uppercase sm:text-6xl">Nothing ships until you say so</h2>
          <p className="mt-5 max-w-lg text-lg text-steel-300">
            When the crew is done, you get the test results, the security report, the review score and every file.
            Deploy it to this machine or your own server, or describe what to change and the crew goes back to work.
          </p>
        </Reveal>
        <Reveal delay={0.1}>
          <ApprovalPreview />
        </Reveal>
      </section>

      {/* guarantees */}
      <section className="border-y hairline bg-steel-950/40">
        <div className="mx-auto max-w-7xl px-5 py-24 sm:px-8">
          <Reveal>
            <h2 className="display max-w-3xl text-5xl uppercase sm:text-6xl">Built like production software</h2>
          </Reveal>
          <dl className="mt-12 grid gap-x-12 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
            {GUARANTEES.map((g, i) => (
              <Reveal key={g.title} delay={i * 0.05}>
                <div className="border-l-2 border-steel-600 pl-5 transition hover:border-molten">
                  <dt className="flex items-center gap-2 font-display text-2xl font-bold">
                    <g.icon className="h-5 w-5 text-quench" /> {g.title}
                  </dt>
                  <dd className="mt-2 text-steel-300">{g.body}</dd>
                </div>
              </Reveal>
            ))}
          </dl>
        </div>
      </section>

      {/* providers */}
      <section className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
        <Reveal>
          <h2 className="font-display text-3xl font-bold">Bring any model. Start with a free one.</h2>
        </Reveal>
        <ul className="mt-8 grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-steel-700 bg-steel-700 sm:grid-cols-3 lg:grid-cols-6">
          {PROVIDERS.map((p) => (
            <li key={p.name} className="bg-steel-900 px-5 py-6 transition hover:bg-steel-850">
              <div className="font-semibold text-steel-100">{p.name}</div>
              <div className="mt-1 text-sm text-steel-400">{p.note}</div>
            </li>
          ))}
        </ul>
      </section>

      {/* closing */}
      <section className="relative overflow-hidden border-t hairline">
        <Embers density={40} />
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-full bg-[radial-gradient(50%_80%_at_50%_100%,rgba(255,138,61,0.22),transparent_70%)]" />
        <div className="relative z-10 mx-auto flex max-w-7xl flex-col items-center px-5 py-28 text-center sm:px-8">
          <h2 className="display text-6xl uppercase sm:text-7xl">What should the crew build first?</h2>
          <Link href="/register" className="mt-10 inline-flex h-14 items-center rounded-2xl bg-molten px-8 text-lg font-semibold text-steel-950 shadow-glow transition hover:scale-[1.03] hover:brightness-110">
            Create a free account
          </Link>
        </div>
      </section>

      <footer className="border-t hairline">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-8 text-sm text-steel-400 sm:px-8">
          <Wordmark />
          <span>Self-hosted. Your code, your servers, your keys.</span>
        </div>
      </footer>
    </div>
  );
}
