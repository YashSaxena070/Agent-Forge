# AgentForge

Describe a small app in plain English, e.g. *"a website for my tea cafe with a menu, opening hours
and a contact page"*. A team of AI agents then plans it, writes the code, writes and runs tests,
fixes what fails, runs a security scan and a code review, packages it as a hardened container,
**asks for your approval**, and deploys it to Docker on your machine or on your own server.

```
 Browser ──► frontend (Next.js)  ── httpOnly-cookie session, proxies API calls
                │
                ├──► backend (Spring Boot, Java 21)        identity & control plane
                │      register / login / refresh rotation / sessions, TOTP 2FA,
                │      organizations, projects, members, encrypted deploy targets,
                │      hash-chained audit log, RS256 JWT + JWKS endpoint
                │
                └──► agent-engine (FastAPI + LangGraph)    the AI software team
                       planner → architect → developer → QA → sandboxed tests ⇄ fix loop
                       → security scan ⇄ fix → reviewer → devops → ⏸ your approval → deploy
                       │                                                     │
                       └─ verifies JWTs via backend JWKS          fetches deploy credentials
                                                                  over an internal API
 PostgreSQL: backend schema (Flyway) + engine runs, events and LangGraph checkpoints
```

## Quick start (Windows)

You need **Docker Desktop**. Nothing else.

```powershell
cd D:\desktop\AgentForge
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1   # makes .env, asks for your LLM key
docker compose up -d --build                                 # first build takes a few minutes
```

Open **http://localhost:3000**, create an account, click **New app**, pick the *Tea cafe website* example
and press **Build it**. Watch the agents in the Activity tab. When the run reaches *Needs your approval*,
look at the files and quality report, then **Approve & deploy**. The app comes up at
`http://localhost:81xx`.

Linux/macOS: `./scripts/setup.sh && docker compose up -d --build`.

### Bring your own API key

Every user connects their own model account: after signing up, **Settings → Model and API key** lets
them pick a provider, paste their key and optionally choose the model and a second, fast model for
planning. The engine checks the key before saving it, stores it encrypted (AES-256-GCM, bound to the
user) and never sends it back to the browser. Until a key is saved, the New app page asks for one and
no build can start. Each run calls the model with its owner's key, so quotas and costs stay with the user.

`LLM_KEY_SOURCE` decides this: `user` (default) as above, `either` to lend the server's `LLM_*` key to
users who have not added their own, or `server` to use only the server's key (a private install).

### Free LLM options

| Provider | Cost | Setup |
|---|---|---|
| **Google Gemini** (default) | free tier | API key from https://aistudio.google.com/apikey |
| **Groq** | free tier | API key from https://console.groq.com/keys |
| **NVIDIA** (recommended) | API key | key from https://build.nvidia.com, `LLM_PROVIDER=nvidia`: Nemotron 3 Ultra, with Nemotron 3.5 Super as fallback |
| **Ollama** | free, local | install https://ollama.com, `ollama pull qwen2.5-coder:7b`, choose option 3 in setup |
| OpenRouter | free `:free` models | `LLM_PROVIDER=openrouter` |
| OpenAI / Anthropic | paid | `LLM_PROVIDER=openai` / `anthropic` |

Free tiers are rate limited. The engine throttles itself (`LLM_REQUESTS_PER_MINUTE`, default 8; NVIDIA 30)
and retries on 429s. After the shared stylesheet, scripts and layout are written, pages are generated
`LLM_PARALLEL_CALLS` at a time (default 1; NVIDIA 4). A typical small app takes roughly 10–20 model calls. If a provider renames a model, set
`LLM_MODEL` in `.env`.

**Two providers.** Planning and design are short calls, so they can run on a fast provider while the
large model writes the code. Set `LLM_PROVIDER_1=groq` and `LLM_GROQ_API_KEY=...` (or the long names
`LLM_PLANNING_PROVIDER` / `LLM_PLANNING_API_KEY`; `LLM_PLANNING_MODEL` is optional). The planner and
architect (`LLM_PLANNING_AGENTS`) then use Groq, while development, QA, fixes and review stay on `LLM_PROVIDER`.
If the planning provider fails, those agents fall back to the main one. `python -m app.llm.check` tests both.

When the main model is overloaded (HTTP 503), out of its daily quota or unavailable, the engine switches to
the fallback models (`LLM_FALLBACK_MODELS`; Gemini default: `gemini-3.6-flash,gemini-3.5-flash-lite`) and
skips the failing model for a few minutes.

**Test your key and models:**

```bash
docker compose exec engine python -m app.llm.check
```

It shows whether the key is accepted and what each model answers. It uses one tiny request per model.

| You see | Meaning |
|---|---|
| HTTP 503 "model is overloaded" | Google's servers are busy. Your key is fine; fallback models take over, or click Retry later |
| HTTP 429 "per day" | Daily free quota used up for that model (Gemini resets at midnight Pacific time) |
| HTTP 400/401 "API key not valid" | Wrong key. Fix `LLM_API_KEY` in `.env`, then `docker compose up -d engine` |
| HTTP 404 | Model renamed or retired. Change `LLM_MODEL` / `LLM_FALLBACK_MODELS` |
| HTTP 413 | Request too large for the model (see `LLM_MAX_REQUEST_TOKENS`) |

## How a run works

| Step | Agent | What happens |
|---|---|---|
| Plan | Planner | Prompt → spec: pages, features, stack, testable acceptance criteria |
| Design | Architect | File plan inside a vetted stack template: `static` nginx site, `node` Express app (frontend + JSON API + SQLite, the default when a backend is needed), or `fastapi` app with SQLite (when Python is asked for) |
| Code | Developer | Writes every file; model output can only touch allowed paths |
| Test | QA | Writes feature tests from the acceptance criteria and a generated outline of the real pages (selectors, headings, list counts, links); platform baseline tests (links, accessibility basics, health, security headers) always run |
| Fix loop | Developer | Failing tests → fix → re-test (up to `MAX_FIX_ITERATIONS`, default 3). The developer sees the failing tests' code next to their failures, can patch long files with search/replace EDIT blocks instead of retyping them (which keeps fixes inside small free-tier context windows), and may correct a wrong test instead of bending the code to it. QA tests use an HTML helper (`tests/htmlutil.py`: CSS-style selectors, visible text, links, images) |
| Test review | QA | When a fix leaves exactly the same tests failing, QA re-checks just those tests against the outline and corrects or removes the wrong ones (once per round; doesn't use a fix attempt) |
| Security | Security | Static rules: secrets, SQL injection, eval, XSS sinks, inline scripts (CSP). High findings → fix loop |
| Review | Reviewer | Scores the release; a weak score triggers one improvement round |
| Package | DevOps | Hardened multi-stage Dockerfile (non-root), CI workflow, docker-compose, Kubernetes manifest, README |
| Approve | **You** | Deploy, request changes (loops back through fix → test → review), finish without deploying, or reject |
| Deploy | DevOps | Builds the image on the target, swaps the container, waits for the health check, **rolls back** on failure |

Generated tests run in a throwaway container with **no network** and CPU, memory and PID limits.
Every step is checkpointed in PostgreSQL, so runs survive restarts. A failed run can be **retried**
from the step that failed. A run in progress can be **cancelled** and resumed later from its last
finished step. The forge line shows which gate (tests, security, review or your feedback) sent the build
back to the developer, and which attempt it is on.

Static sites get a **live preview** in the run page (desktop, laptop, tablet and phone sizes) before you
deploy anything. The preview is served in a sandboxed frame without same-origin rights, through a signed
link that expires after two hours (`PREVIEW_TTL_SECONDS`), so generated code can never act as you.

## Deploying to your own server

Locally, the engine uses the Docker socket. To deploy to another machine, expose its Docker API
with TLS (Docker's documented *Protect the Docker daemon socket*: generate a CA plus server and client
certificates, then start `dockerd` with `--tlsverify` on port 2376). Then go to **Settings → Deploy
targets → Add server**, paste `ca.pem`, `cert.pem` and `key.pem`, and save. The connection is tested
right away. Certificates are stored AES-256-GCM encrypted by the backend. The UI never gets them back.
Only the engine can read them, through a token-protected internal API, at deploy time, and every
read is audit-logged. When you approve a release, choose the server in the **Deploy to** list.

On a shared server, set `ALLOW_LOCAL_DEPLOY=false` so users can only deploy to their own targets.

## Security model

* RS256 JWTs (15 min access, 30-day rotating refresh with reuse detection). Signing keys are generated on
  first start and persisted in a volume. The engine verifies tokens through the JWKS endpoint.
* The browser never sees tokens: the Next.js server keeps them in `httpOnly`, `SameSite` cookies.
* Optional TOTP two-factor login with hashed one-time backup codes and lockout. Each code is accepted
  once (replayed codes are refused, also under concurrent sign-ins).
* Sign-in throttling: after 10 wrong passwords for an email within 15 minutes, that email is locked for
  15 minutes (`429` with `Retry-After`). Emails are case-insensitive.
* Strict Content-Security-Policy with a per-request nonce (`'strict-dynamic'`), `frame-ancestors 'none'`,
  HSTS, `nosniff` and a locked-down `Permissions-Policy` on every page.
* Errors never leak internals: expected problems return a clear 4xx message, anything else a 500 with a
  short reference that matches the server log.
* Organization roles (OWNER/ADMIN/DEVELOPER/VIEWER) control projects and who may deploy.
* Append-only, SHA-256 hash-chained audit log, enforced by a DB trigger, covering logins, MFA changes,
  deploy-target creation and credential access.
* Generated code is confined to allowed paths. Dockerfiles, web-server config, security middleware and
  baseline tests come from templates the model cannot overwrite.

## Development

```bash
docker compose -f docker-compose.dev.yml up -d           # PostgreSQL only
cd backend && ./mvnw spring-boot:run                     # :8080 (dev profile, ephemeral JWT key)
cd agent-engine && pip install -r requirements-dev.txt && uvicorn app.main:app --reload   # :8000
cd frontend && npm install && npm run dev                # :3000
```

### Tests

| Suite | Command | What it covers |
|---|---|---|
| Engine | `cd agent-engine && pytest` | Units plus offline pipeline runs with a scripted LLM: fix loops, retry, cancel/resume, preview, failure mapping |
| Backend | `cd backend && ./mvnw verify` | Units and the Spring context against PostgreSQL (`INTEGRATION_TESTS=true`) |
| Frontend | `cd frontend && npm run lint && npm run typecheck && npm run build` | Lint, types, production build |
| System | `make up && make e2e` | The running stack through the web proxy: auth, MFA, throttling, tenants, invitations, deploy targets, engine API, error handling, security headers, and a real browser (Playwright) checking the CSP, hydration and the main flows |
| Full run | `make e2e-full` | One real app built by the LLM in `.env`: tests, preview, deploy to local Docker, stop, delete (spends quota, about 10 minutes) |

The system tests need Python with `pip install -r e2e/requirements.txt`; the browser tests also need
`pip install playwright && playwright install chromium` and skip without it.

## Monitoring

**Built in: the Monitoring page** (left menu). Nothing extra to install or pay for:

* **Your builds:** runs per day by outcome, success rate, median build time (prompt to ready for
  approval), time per stage, how often tests pass first time, model calls and tokens per agent.
  Read from the database, so history survives restarts (24 hours to 90 days).
* **Your deployed apps:** up or down, for how long, and response time. The engine checks each app's
  health URL every minute (`APP_PROBE_INTERVAL_SECONDS`, 0 turns it off).
* **Platform** (only for `MONITORING_ADMIN_EMAILS`; empty = every signed-in user, fine for a private
  install): engine, backend and database up with their latency, the server's CPU load, memory and
  disk, and each LLM model's success rate, median call time and failures (timeouts, overload, quota)
  since the engine started.

**Optional, for long-term charts and alerts:** the engine also exposes Prometheus metrics at
`/metrics` (private network only, never through the web proxy). Two free ways to use them:

| Profile (`COMPOSE_PROFILES`) | What runs | Where you look |
|---|---|---|
| `monitoring` | Prometheus, Grafana (open source), Alertmanager, node-exporter on this machine | Grafana at 127.0.0.1:3001 (`admin` / `GRAFANA_ADMIN_PASSWORD`), alerts to Telegram (`ALERT_TELEGRAM_*`) or email (`ALERT_EMAIL_*`, `ALERT_SMTP_*`) |
| `grafana-cloud` | one Grafana Alloy agent, nothing stored here | Grafana Cloud's free plan (`GRAFANA_CLOUD_PROMETHEUS_URL`, `_USER`, `GRAFANA_CLOUD_API_KEY`); import `monitoring/grafana/dashboards/agentforge.json` |

Alert rules: [monitoring/prometheus/alerts.yml](monitoring/prometheus/alerts.yml) (service down, error
rates, runs failing or stuck, LLM failures and timeouts, deployed app down, disk, memory, CPU).

## Layout

```
backend/        Spring Boot identity & control plane (Flyway migrations in src/main/resources/db/migration)
agent-engine/   FastAPI + LangGraph engine
  app/agents/     planner, architect, developer, tester (QA), security, reviewer, devops
  app/pipeline/   LangGraph graph, run manager, events, workspace
  app/stacks/     vetted templates for generated apps (static, node, fastapi)
  app/sandbox/    isolated test runner
  app/deploy/     Docker deployer (local socket or remote TLS), health check + rollback
frontend/       Next.js 14 UI and backend-for-frontend
infra/ monitoring/ scripts/   compose helpers, Prometheus/Grafana, setup and cleanup scripts
```

## Limits

AgentForge is built for **small** apps: up to about 8 pages, static sites, or a Node.js (Express) or FastAPI app with SQLite.
Output quality depends on the model. Free models work for brochure sites and simple forms. Larger
models do noticeably better on multi-page CRUD apps. Every release goes through your approval for
exactly that reason.
