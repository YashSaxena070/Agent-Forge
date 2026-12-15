"""Client for the Spring Boot backend (projects, deploy-target credentials)."""

from __future__ import annotations

import httpx

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import Principal
from app.deploy.docker_deployer import DeployTarget

log = get_logger(__name__)


class BackendUnavailable(RuntimeError):
    """The backend could not be reached or answered with a server error."""


class BackendClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._http = httpx.AsyncClient(base_url=settings.backend_url.rstrip("/"), timeout=15)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _get(self, path: str, **kwargs) -> httpx.Response:
        try:
            r = await self._http.get(path, **kwargs)
        except httpx.HTTPError as exc:
            log.warning("backend.unreachable", path=path, error=type(exc).__name__)
            raise BackendUnavailable("The AgentForge backend is not reachable right now. Try again shortly.") from exc
        if r.status_code >= 500:
            log.warning("backend.error", path=path, status=r.status_code)
            raise BackendUnavailable("The AgentForge backend had a problem. Try again shortly.")
        return r

    async def check_project_access(self, principal: Principal, organization_id: str, project_id: str) -> dict:
        """Authorisation is owned by the backend: ask it with the caller's own token."""
        if self.settings.auth_disabled:
            return {"id": project_id, "organizationId": organization_id}
        r = await self._get(
            f"/api/v1/organizations/{organization_id}/projects/{project_id}",
            headers={"Authorization": f"Bearer {principal.token}"},
        )
        if r.status_code != 200:
            # 400 (malformed id), 401, 403 and 404 all mean the same thing to the caller
            raise PermissionError("You do not have access to this project")
        try:
            return r.json().get("data") or {}
        except ValueError:
            raise BackendUnavailable("The AgentForge backend sent an unexpected answer.") from None

    async def resolve_deploy_target(self, target_id: str, organization_id: str, user_id: str) -> DeployTarget:
        """Fetch decrypted credentials over the internal, token-protected API."""
        if not self.settings.internal_api_token:
            raise PermissionError("INTERNAL_API_TOKEN is not configured; remote deploy targets are unavailable")
        r = await self._get(
            f"/api/v1/internal/deploy-targets/{target_id}",
            params={"organizationId": organization_id, "userId": user_id},
            headers={"X-Internal-Token": self.settings.internal_api_token},
        )
        if r.status_code != 200:
            raise LookupError("Deploy target not found or not accessible")
        d = r.json().get("data") or {}
        return DeployTarget(
            id=d.get("id"),
            name=d.get("name") or "Remote Docker",
            type=d.get("type") or "REMOTE_DOCKER_TLS",
            docker_host=d.get("dockerHost"),
            public_host=d.get("publicHost"),
            tls_ca_cert=d.get("tlsCaCert"),
            tls_client_cert=d.get("tlsClientCert"),
            tls_client_key=d.get("tlsClientKey"),
            registry_url=d.get("registryUrl"),
            registry_username=d.get("registryUsername"),
            registry_password=d.get("registryPassword"),
        )
