"""Deployment helpers: connectivity check for targets, undeploy."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.core.backend_client import BackendUnavailable
from app.core.logging import get_logger
from app.core.security import Principal, get_principal
from app.deploy.docker_deployer import DeployError, DeployTarget

log = get_logger(__name__)

router = APIRouter(prefix="/api/v1", tags=["deploy"])


class CheckTarget(BaseModel):
    targetId: str | None = None
    organizationId: str | None = None


async def resolve_for_user(request: Request, principal: Principal, target_id: str | None, org_id: str | None) -> DeployTarget:
    svc = request.app.state.services
    if target_id in (None, "", "local"):
        if not svc.settings.allow_local_deploy:
            raise HTTPException(403, "Local Docker deployment is disabled on this server")
        return DeployTarget()
    if not org_id:
        raise HTTPException(422, "organizationId is required for remote targets")
    try:
        return await svc.backend.resolve_deploy_target(target_id, org_id, principal.user_id)
    except (LookupError, PermissionError) as exc:
        raise HTTPException(404, str(exc)) from None
    except BackendUnavailable as exc:
        raise HTTPException(502, str(exc)) from None


@router.post("/deploy-targets/check")
async def check_target(body: CheckTarget, request: Request, principal: Principal = Depends(get_principal)) -> dict:
    target = await resolve_for_user(request, principal, body.targetId, body.organizationId)
    try:
        return await asyncio.to_thread(request.app.state.services.deployer.check, target)
    except DeployError as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - a connectivity check reports, it never fails
        log.warning("deploy.check_failed", error=type(exc).__name__)
        return {"ok": False, "error": f"Could not check the target ({type(exc).__name__})"}


@router.post("/runs/{run_id}/undeploy")
async def undeploy(run_id: str, request: Request, principal: Principal = Depends(get_principal)) -> dict:
    svc = request.app.state.services
    run = await svc.db.get_run(run_id)
    if not run or (run.owner_id != principal.user_id and not principal.is_admin):
        raise HTTPException(404, "Run not found")
    if not run.deployment:
        raise HTTPException(409, "Run is not deployed")
    target = await resolve_for_user(request, principal, run.deployment.get("target_id"), run.organization_id)
    slug = run.deployment["container"].removeprefix("af-").rsplit("-", 1)[0]
    try:
        removed = await asyncio.to_thread(svc.deployer.stop, target, slug)
    except DeployError as exc:
        raise HTTPException(502, str(exc)) from None
    await svc.db.update_run(run_id, deployment={**run.deployment, "status": "stopped"})
    await svc.bus.emit(run_id, "deploy.stopped", "devops", f"Stopped {removed} container(s)", None)
    return {"removed": removed}
