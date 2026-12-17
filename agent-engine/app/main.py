"""AgentForge agent engine: FastAPI entrypoint."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.api import deploy as deploy_api
from app.api import llm_keys as llm_keys_api
from app.api import monitoring as monitoring_api
from app.api import preview as preview_api
from app.api import runs as runs_api
from app.core.backend_client import BackendClient
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.core.metrics import Metrics, metrics
from app.deploy.docker_deployer import DeployTarget, DockerDeployer
from app.deploy.probe import AppProber
from app.llm.client import LLM, PRESETS, LazyChatLLM
from app.llm.keys import KeyService
from app.pipeline.events import EventBus
from app.pipeline.graph import Deps
from app.pipeline.manager import RunManager
from app.sandbox.runner import SandboxRunner
from app.store.db import Database

log = get_logger(__name__)


@dataclass
class Services:
    settings: Settings
    db: Database
    bus: EventBus
    backend: BackendClient
    deployer: DockerDeployer
    deps: Deps
    manager: RunManager
    metrics: Metrics
    prober: AppProber | None = None


def create_app(settings: Settings | None = None, llm: LLM | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json=settings.env != "development")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.workspace_dir.mkdir(parents=True, exist_ok=True)
        if settings.is_sqlite:
            from pathlib import Path

            Path(settings.database_url.split(":///", 1)[-1]).parent.mkdir(parents=True, exist_ok=True)
        from app.store.dburl import ensure_database

        if await ensure_database(settings.db):
            log.info("db.created", database=settings.db.name)
        db = Database(settings.db.sqlalchemy_url)
        await db.create_all()
        bus = EventBus(db)
        backend = BackendClient(settings)
        deployer = DockerDeployer(settings)

        async def resolve_target(run_id: str, target_id: str | None) -> DeployTarget:
            if target_id in (None, "", "local"):
                if not settings.allow_local_deploy:
                    raise PermissionError("Local Docker deployment is disabled")
                return DeployTarget()
            run = await db.get_run(run_id)
            if not run or not run.organization_id:
                raise LookupError("Remote targets need the run to belong to a project")
            return await backend.resolve_deploy_target(target_id, run.organization_id, run.owner_id)

        shared = llm or LazyChatLLM(settings)
        keys = KeyService(settings, db, shared, force_shared=llm is not None)
        deps = Deps(
            settings=settings,
            llm=shared,
            keys=keys,
            db=db,
            bus=bus,
            sandbox=SandboxRunner(settings),
            deployer=deployer,
            resolve_target=resolve_target,
        )
        manager = RunManager(deps)
        await manager.start()
        metrics().runs_active.set_function(lambda: len(manager._tasks))
        prober = AppProber(settings, db)
        prober.start()
        app.state.services = Services(settings, db, bus, backend, deployer, deps, manager, metrics(), prober)
        log.info("engine.started", provider=settings.llm_provider, env=settings.env)
        try:
            yield
        finally:
            await prober.stop()
            await manager.stop()
            await backend.aclose()
            await db.dispose()

    app = FastAPI(
        title="AgentForge Agent Engine",
        version="1.0.0",
        description="Multi-agent pipeline that plans, builds, tests and deploys small web apps.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def observe(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        if not path.endswith("/stream"):
            metrics().http_latency.labels(request.method, path, response.status_code).observe(
                time.perf_counter() - started
            )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("http.unhandled", path=request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    app.state.preview_key = preview_api.preview_key(settings)
    app.include_router(runs_api.router)
    app.include_router(deploy_api.router)
    app.include_router(llm_keys_api.router)
    app.include_router(monitoring_api.router)
    app.include_router(preview_api.router)

    @app.get("/health", tags=["ops"])
    async def health() -> dict:
        return {"status": "ok", "service": settings.service_name}

    @app.get("/ready", tags=["ops"])
    async def ready(request: Request) -> dict:
        from sqlalchemy import text

        async with request.app.state.services.db.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ready"}

    @app.get("/metrics", tags=["ops"], include_in_schema=False)
    async def prometheus() -> PlainTextResponse:
        return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/api/v1/system/info", tags=["ops"])
    async def system_info(request: Request) -> dict:
        svc = request.app.state.services
        return {
            "llmKeySource": svc.deps.keys.source if svc.deps.keys else "server",
            "llmProvider": settings.llm_provider,
            "llmModel": settings.llm_model or PRESETS.get(settings.llm_provider, PRESETS["gemini"]).default_model,
            "sandbox": svc.deps.sandbox.mode(),
            "allowLocalDeploy": settings.allow_local_deploy,
            "maxFixIterations": settings.max_fix_iterations,
        }

    return app


app = create_app()
