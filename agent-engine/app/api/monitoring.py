"""Monitoring page data: your runs, your deployed apps and (for admins) the platform's health.

Run statistics come from the database, so they survive restarts and cover any range. LLM model
statistics come from the engine's in-memory metrics (since the engine last started). Deployed-app
health comes from the background probe. No external monitoring service is needed.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import statistics
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Query, Request
from prometheus_client import REGISTRY
from sqlalchemy import select, text

from app.core.config import Settings
from app.core.security import Principal, get_principal
from app.store.db import ACTIVE, Run, RunEvent, iso

router = APIRouter(prefix="/api/v1/monitoring", tags=["monitoring"])

_STARTED = time.time()
_OK = {"deployed", "completed", "awaiting_approval"}
_STOPPED = {"rejected", "cancelled"}
# The order the pipeline runs them in (the chart lists stages in this order).
STAGES = [
    "queued",
    "planning",
    "designing",
    "coding",
    "testing",
    "fixing",
    "securing",
    "reviewing",
    "packaging",
    "awaiting_approval",
    "deploying",
]


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _median(values: list[float]) -> float | None:
    return round(statistics.median(values), 1) if values else None


def _p90(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))], 1)


def is_monitoring_admin(settings: Settings, principal: Principal) -> bool:
    allowed = {e.strip().lower() for e in settings.monitoring_admin_emails.split(",") if e.strip()}
    return principal.is_admin or not allowed or principal.email.lower() in allowed


def summarize_runs(runs: list[Run], events: list[RunEvent], days: int, now: datetime) -> dict[str, Any]:
    """Pure: run counts, a per-day series, stage times, build times and fix rounds."""
    by_run: dict[str, list[RunEvent]] = defaultdict(list)
    for e in sorted(events, key=lambda e: (e.run_id, e.id)):
        by_run[e.run_id].append(e)

    start = (now - timedelta(days=days - 1)).date()
    daily = {
        (start + timedelta(days=i)).isoformat(): {"ok": 0, "failed": 0, "stopped": 0, "running": 0} for i in range(days)
    }
    stage_times: dict[str, list[float]] = defaultdict(list)
    builds: list[float] = []
    fix_rounds: list[int] = []
    counts = {"started": len(runs), "ok": 0, "failed": 0, "stopped": 0, "running": 0, "waiting": 0, "live": 0}

    for run in runs:
        status = run.status
        bucket = (
            "ok"
            if status in _OK
            else "failed"
            if status == "failed"
            else "stopped"
            if status in _STOPPED
            else "running"
        )
        counts[bucket] += 1
        counts["waiting"] += status == "awaiting_approval"
        counts["live"] += status == "deployed" and (run.deployment or {}).get("status") != "stopped"
        day = _aware(run.created_at).date().isoformat()
        if day in daily:
            daily[day][bucket] += 1

        # stage times: from each status change to the next one
        changes = [(e.message, _aware(e.ts)) for e in by_run.get(run.id, []) if e.type == "run.status"]
        for (stage, began), (_, ended) in zip(changes, changes[1:], strict=False):
            if stage in STAGES and stage != "awaiting_approval":  # waiting for a person is not build time
                stage_times[stage].append((ended - began).total_seconds())
        ready = next((ts for stage, ts in changes if stage == "awaiting_approval"), None)
        if ready:
            builds.append((ready - _aware(run.created_at)).total_seconds())
            fix_rounds.append(sum(1 for stage, ts in changes if stage == "fixing" and ts <= ready))

    return {
        "counts": counts,
        "successRate": round(counts["ok"] / (counts["ok"] + counts["failed"]), 3)
        if counts["ok"] + counts["failed"]
        else None,
        "build": {"medianSeconds": _median(builds), "p90Seconds": _p90(builds), "runs": len(builds)},
        "firstTimePassRate": round(sum(1 for r in fix_rounds if r == 0) / len(fix_rounds), 3) if fix_rounds else None,
        "medianFixRounds": _median([float(r) for r in fix_rounds]),
        "daily": [{"date": d, **v} for d, v in daily.items()],
        "stages": [
            {
                "stage": s,
                "medianSeconds": _median(stage_times[s]),
                "p90Seconds": _p90(stage_times[s]),
                "samples": len(stage_times[s]),
            }
            for s in STAGES
            if stage_times.get(s)
        ],
    }


def summarize_agents(runs: list[Run]) -> list[dict[str, Any]]:
    totals: dict[str, dict[str, int]] = defaultdict(lambda: {"calls": 0, "inputTokens": 0, "outputTokens": 0})
    for run in runs:
        for agent, use in (run.usage or {}).items():
            t = totals[agent]
            t["calls"] += int(use.get("calls", 0) or 0)
            t["inputTokens"] += int(use.get("input", 0) or 0)
            t["outputTokens"] += int(use.get("output", 0) or 0)
    return sorted(({"agent": a, **t} for a, t in totals.items()), key=lambda x: -x["outputTokens"])


def _histogram_median(buckets: list[tuple[float, float]]) -> float | None:
    """Median from cumulative Prometheus buckets [(le, count)], interpolated inside the bucket."""
    if not buckets or buckets[-1][1] <= 0:
        return None
    target, low_le, low_count = buckets[-1][1] / 2, 0.0, 0.0
    for le, count in buckets:
        if count >= target:
            if le == float("inf"):
                return round(low_le, 2)
            share = (target - low_count) / (count - low_count) if count > low_count else 1
            return round(low_le + (le - low_le) * share, 2)
        low_le, low_count = le, count
    return None


def llm_models() -> list[dict[str, Any]]:
    """Per-model calls, failures by reason and median call time, since the engine started."""
    models: dict[tuple[str, str], dict[str, Any]] = {}
    buckets: dict[tuple[str, str], dict[float, float]] = defaultdict(lambda: defaultdict(float))
    for family in REGISTRY.collect():
        if family.name == "agentforge_llm_calls":
            for s in family.samples:
                if s.name.endswith("_total"):
                    key = (s.labels["provider"], s.labels["model"])
                    m = models.setdefault(
                        key, {"provider": key[0], "model": key[1], "calls": 0, "ok": 0, "failures": {}}
                    )
                    m["calls"] += s.value
                    if s.labels["outcome"] == "ok":
                        m["ok"] += s.value
                    else:
                        m["failures"][s.labels["outcome"]] = m["failures"].get(s.labels["outcome"], 0) + s.value
        elif family.name == "agentforge_llm_call_seconds":
            for s in family.samples:
                if s.name.endswith("_bucket"):
                    buckets[(s.labels["provider"], s.labels["model"])][float(s.labels["le"])] += s.value
    out = []
    for key, m in models.items():
        cumulative = sorted(buckets.get(key, {}).items())
        out.append(
            {
                **m,
                "calls": int(m["calls"]),
                "ok": int(m["ok"]),
                "failures": {k: int(v) for k, v in m["failures"].items()},
                "medianSeconds": _histogram_median(cumulative),
            }
        )
    return sorted(out, key=lambda m: -m["calls"])


def server_stats(data_dir: str) -> dict[str, Any]:
    stats: dict[str, Any] = {"cpus": os.cpu_count()}
    try:
        stats["load1"], stats["load5"], stats["load15"] = (round(x, 2) for x in os.getloadavg())
    except OSError:
        pass
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            mem = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in f if ":" in line}
        stats["memoryTotal"], stats["memoryAvailable"] = mem.get("MemTotal"), mem.get("MemAvailable")
    except OSError:
        pass
    try:
        usage = shutil.disk_usage(data_dir if os.path.isdir(data_dir) else "/")
        stats["diskTotal"], stats["diskFree"] = usage.total, usage.free
    except OSError:
        pass
    return stats


async def _timed(coro) -> tuple[bool, float | None, str | None]:
    started = time.perf_counter()
    try:
        await coro
        return True, round((time.perf_counter() - started) * 1000), None
    except Exception as exc:  # noqa: BLE001 - shown on the page as "down"
        return False, None, f"{type(exc).__name__}: {str(exc)[:160]}"


async def platform(request: Request) -> dict[str, Any]:
    svc = request.app.state.services
    s: Settings = svc.settings

    async def db_ping() -> None:
        async with svc.db.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    async def backend_ping() -> None:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{s.backend_url}/actuator/health")
            r.raise_for_status()

    (db_up, db_ms, db_err), (be_up, be_ms, be_err) = await asyncio.gather(_timed(db_ping()), _timed(backend_ping()))
    host = s.database_url.split("@")[-1].split("/")[0].split("?")[0] if "@" in s.database_url else "local file"
    return {
        "services": [
            {"name": "Engine", "up": True, "latencyMs": 0, "detail": f"running for {int(time.time() - _STARTED)} s"},
            {"name": "Backend", "up": be_up, "latencyMs": be_ms, "detail": be_err},
            {"name": "Database", "up": db_up, "latencyMs": db_ms, "detail": db_err or host},
        ],
        "llm": {
            "provider": s.llm_provider,
            "planningProvider": s.llm_planning_provider if s.planning_agents else None,
            "planningAgents": sorted(s.planning_agents),
            "models": llm_models(),
            "since": datetime.fromtimestamp(_STARTED, UTC).isoformat(),
        },
        "server": server_stats(str(s.workspace_dir)),
        "runsActive": len(svc.manager._tasks),
    }


@router.get("")
async def overview(
    request: Request,
    days: int = Query(default=7, ge=1, le=90),
    principal: Principal = Depends(get_principal),
) -> dict[str, Any]:
    svc = request.app.state.services
    now = datetime.now(UTC)
    since = now - timedelta(days=days)

    async def load() -> tuple[list[Run], list[RunEvent], list[Run]]:
        async with svc.db.sessions() as session:
            mine = select(Run.id).where(Run.owner_id == principal.user_id, Run.created_at >= since)
            runs = list(
                (
                    await session.scalars(
                        select(Run).where(Run.owner_id == principal.user_id, Run.created_at >= since).limit(2000)
                    )
                ).all()
            )
            events = list(
                (
                    await session.scalars(
                        select(RunEvent).where(RunEvent.run_id.in_(mine), RunEvent.type == "run.status")
                    )
                ).all()
            )
            live = list(
                (
                    await session.scalars(
                        select(Run).where(Run.owner_id == principal.user_id, Run.status == "deployed")
                    )
                ).all()
            )
            return runs, events, live

    admin = is_monitoring_admin(svc.settings, principal)
    (runs, events, live), plat = await asyncio.gather(load(), platform(request) if admin else asyncio.sleep(0))

    prober = getattr(svc, "prober", None)
    checks = prober.last if prober else {}
    apps = []
    for run in live:
        dep = run.deployment or {}
        if dep.get("status") == "stopped":
            continue
        check = checks.get(run.id)
        apps.append(
            {
                "runId": run.id,
                "app": run.app_name or (run.spec or {}).get("app_name") or run.id[:8],
                "url": dep.get("url"),
                "target": dep.get("target_name", "local"),
                "deployedAt": iso(run.updated_at),
                "up": check["up"] if check else None,
                "responseSeconds": check["responseSeconds"] if check else None,
                "checkedAt": datetime.fromtimestamp(check["checkedAt"], UTC).isoformat() if check else None,
                "since": datetime.fromtimestamp(check["since"], UTC).isoformat() if check else None,
            }
        )

    return {
        "days": days,
        "generatedAt": now.isoformat(),
        "runs": summarize_runs(runs, events, days, now),
        "agents": summarize_agents(runs),
        "apps": sorted(apps, key=lambda a: (a["up"] is not False, a["app"])),
        "probeIntervalSeconds": svc.settings.app_probe_interval_seconds,
        "platform": plat if admin else None,
        "running": sum(1 for r in runs if r.status in {str(x) for x in ACTIVE}),
    }
