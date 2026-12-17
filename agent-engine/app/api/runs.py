"""REST + SSE API for pipeline runs."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from app.api import preview
from app.core.backend_client import BackendUnavailable
from app.core.security import Principal, get_principal
from app.pipeline.workspace import WorkspaceError
from app.store.db import ACTIVE, TERMINAL, Run, RunStatus, iso

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])


UUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"


class CreateRun(BaseModel):
    prompt: str = Field(min_length=10, max_length=4000)
    organizationId: str | None = Field(default=None, pattern=UUID_PATTERN)
    projectId: str | None = Field(default=None, pattern=UUID_PATTERN)


class Decision(BaseModel):
    action: Literal["deploy", "revise", "finish", "reject"]
    targetId: str | None = Field(default=None, description="Deploy target id; omit or 'local' for local Docker")
    hostPort: int | None = Field(default=None, ge=1024, le=65535)
    feedback: str | None = Field(default=None, max_length=4000)


class Retry(BaseModel):
    hint: str | None = Field(default=None, max_length=2000)


def _svc(request: Request):
    return request.app.state.services


async def _owned_run(request: Request, run_id: str, principal: Principal) -> Run:
    run = await _svc(request).db.get_run(run_id)
    if not run or (run.owner_id != principal.user_id and not principal.is_admin):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    return run


NO_KEY = "Add your model API key in Settings before starting a build."


async def _require_key(svc, principal: Principal) -> None:
    """Bring your own key: no build starts until its owner has a model key (or the server lends one)."""
    if svc.deps.keys and not await svc.deps.keys.ready(principal.user_id):
        raise HTTPException(status.HTTP_412_PRECONDITION_FAILED, NO_KEY)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_run(body: CreateRun, request: Request, principal: Principal = Depends(get_principal)) -> dict:
    svc = _svc(request)
    if bool(body.organizationId) != bool(body.projectId):
        raise HTTPException(422, "organizationId and projectId must be given together")
    if body.projectId:
        try:
            await svc.backend.check_project_access(principal, body.organizationId, body.projectId)
        except PermissionError as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from None
        except BackendUnavailable as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None

    await _require_key(svc, principal)
    mine = await svc.db.list_runs(principal.user_id, limit=50)
    active = [r for r in mine if r.status in {str(s) for s in ACTIVE}]
    if len(active) >= svc.settings.max_active_runs_per_user:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many runs in progress; wait for one to finish")

    run = await svc.db.create_run(
        owner_id=principal.user_id,
        owner_email=principal.email,
        organization_id=body.organizationId,
        project_id=body.projectId,
        prompt=body.prompt.strip(),
        status=str(RunStatus.QUEUED),
    )
    await svc.bus.emit(run.id, "run.created", "user", body.prompt.strip()[:500], None)
    await svc.manager.launch(run.id, body.prompt.strip())
    svc.metrics.runs_started.inc()
    return run.to_dict()


@router.get("")
async def list_runs(
    request: Request, projectId: str | None = None, principal: Principal = Depends(get_principal)
) -> list[dict]:
    return [r.to_dict() for r in await _svc(request).db.list_runs(principal.user_id, projectId)]


@router.get("/{run_id}")
async def get_run(run_id: str, request: Request, principal: Principal = Depends(get_principal)) -> dict:
    run = await _owned_run(request, run_id, principal)
    data = run.to_dict()
    data["executing"] = _svc(request).manager.is_running(run_id)
    return data


@router.get("/{run_id}/events")
async def get_events(
    run_id: str, request: Request, after: int = 0, principal: Principal = Depends(get_principal)
) -> list[dict]:
    await _owned_run(request, run_id, principal)
    return [e.to_dict() for e in await _svc(request).db.events_after(run_id, after)]


@router.get("/{run_id}/stream")
async def stream_events(
    run_id: str, request: Request, after: int = 0, principal: Principal = Depends(get_principal)
):
    """Server-Sent Events: replays history after `after`, then streams live events."""
    await _owned_run(request, run_id, principal)
    svc = _svc(request)
    last_id = int(request.headers.get("last-event-id") or after or 0)

    async def gen():
        queue = svc.bus.subscribe(run_id)
        try:
            nonlocal last_id
            for ev in await svc.db.events_after(run_id, last_id):
                last_id = ev.id
                yield {"id": str(ev.id), "event": "run-event", "data": json.dumps(ev.to_dict())}
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield {"event": "ping", "data": "{}"}
                    continue
                if payload["id"] <= last_id:
                    continue
                last_id = payload["id"]
                yield {"id": str(payload["id"]), "event": "run-event", "data": json.dumps(payload)}
        finally:
            svc.bus.unsubscribe(run_id, queue)

    return EventSourceResponse(gen(), headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


@router.get("/{run_id}/files")
async def list_files(run_id: str, request: Request, principal: Principal = Depends(get_principal)) -> list[dict]:
    await _owned_run(request, run_id, principal)
    ws = _svc(request).deps.workspace(run_id)
    return [{"path": p, "size": (ws.root / p).stat().st_size} for p in ws.files()]


@router.get("/{run_id}/files/content")
async def file_content(
    run_id: str, request: Request, path: str = Query(min_length=1), principal: Principal = Depends(get_principal)
) -> dict:
    await _owned_run(request, run_id, principal)
    ws = _svc(request).deps.workspace(run_id)
    try:
        if not ws.exists(path):
            raise HTTPException(404, "File not found")
        return {"path": path, "content": ws.read(path)}
    except (WorkspaceError, UnicodeDecodeError):
        raise HTTPException(400, "Invalid path") from None


@router.get("/{run_id}/download")
async def download(run_id: str, request: Request, principal: Principal = Depends(get_principal)) -> Response:
    run = await _owned_run(request, run_id, principal)
    ws = _svc(request).deps.workspace(run_id)
    name = (run.spec or {}).get("slug") or run_id[:8]
    data = await asyncio.to_thread(ws.zip_bytes)
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}.zip"'},
    )


@router.post("/{run_id}/decision")
async def decide(run_id: str, body: Decision, request: Request, principal: Principal = Depends(get_principal)) -> dict:
    svc = _svc(request)
    run = await _owned_run(request, run_id, principal)
    if run.status != RunStatus.AWAITING_APPROVAL or svc.manager.is_running(run_id):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Run is not awaiting approval (status: {run.status})")
    if body.action == "revise" and not (body.feedback or "").strip():
        raise HTTPException(422, "Describe the changes you want")
    if body.action == "deploy":
        local = body.targetId in (None, "", "local")
        if local and not svc.settings.allow_local_deploy:
            raise HTTPException(403, "Local Docker deployment is disabled on this server; choose a deploy target")
        if not local and not run.organization_id:
            raise HTTPException(422, "Remote deploy targets require the run to belong to a project")
    decision = body.model_dump()
    await svc.bus.emit(
        run_id,
        "approval.decision",
        "user",
        {"deploy": "Approved for deployment", "revise": "Changes requested", "finish": "Finished without deploying", "reject": "Rejected"}[body.action],
        {"action": body.action, "targetId": body.targetId, "hostPort": body.hostPort},
    )
    await svc.manager.resume(run_id, decision)
    return {"ok": True}


@router.post("/{run_id}/retry")
async def retry(run_id: str, request: Request, body: Retry | None = None, principal: Principal = Depends(get_principal)) -> dict:
    svc = _svc(request)
    run = await _owned_run(request, run_id, principal)
    if run.status not in (RunStatus.FAILED, RunStatus.CANCELLED) or svc.manager.is_running(run_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Only failed or cancelled runs can be retried")
    await _require_key(svc, principal)
    try:
        await svc.manager.retry(run_id, body.hint if body else None)
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return {"ok": True}


@router.post("/{run_id}/cancel")
async def cancel(run_id: str, request: Request, principal: Principal = Depends(get_principal)) -> dict:
    """Stops a run in progress. Finished steps are kept, so retry continues where it stopped."""
    svc = _svc(request)
    run = await _owned_run(request, run_id, principal)
    if run.status == RunStatus.DEPLOYING:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A deployment is in progress and cannot be interrupted; wait for it to finish"
        )
    if run.status not in {str(s) for s in ACTIVE}:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Only runs in progress can be cancelled (status: {run.status})")
    await svc.manager.cancel(run_id)
    await svc.db.update_run(
        run_id, status=str(RunStatus.CANCELLED), error="Cancelled. Retry to continue from the last finished step."
    )
    await svc.bus.emit(run_id, "run.cancelled", "user", "Run cancelled", None)
    await svc.bus.emit(run_id, "run.status", "system", "cancelled", {"status": "cancelled"})
    return {"ok": True}


@router.post("/{run_id}/preview")
async def create_preview(run_id: str, request: Request, principal: Principal = Depends(get_principal)) -> dict:
    """A short-lived link that shows the generated website (static sites only)."""
    svc = _svc(request)
    run = await _owned_run(request, run_id, principal)
    if run.stack != "static":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Live preview is available for static websites. Deploy this app to try it."
        )
    if not svc.deps.workspace(run_id).exists("site/index.html"):
        raise HTTPException(status.HTTP_409_CONFLICT, "There is nothing to preview yet")
    token, expires = preview.sign(request.app.state.preview_key, run_id, svc.settings.preview_ttl_seconds)
    return {"path": f"/api/v1/preview/{token}/", "expiresAt": iso(datetime.fromtimestamp(expires, UTC))}


@router.delete("/{run_id}", status_code=204)
async def delete_run(run_id: str, request: Request, principal: Principal = Depends(get_principal)) -> Response:
    svc = _svc(request)
    run = await _owned_run(request, run_id, principal)
    if run.status not in {str(s) for s in TERMINAL} | {str(RunStatus.AWAITING_APPROVAL)} or svc.manager.is_running(run_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Run is still executing")
    if run.deployment and run.deployment.get("status") != "stopped":
        # deleting the record would orphan the running container
        raise HTTPException(status.HTTP_409_CONFLICT, "Stop the running app before deleting it")
    svc.deps.workspace(run_id).remove()
    await svc.db.delete_run(run_id)
    return Response(status_code=204)
