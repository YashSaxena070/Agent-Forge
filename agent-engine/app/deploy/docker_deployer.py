"""Deploys a generated app to a Docker host.

Supported targets
* LOCAL_DOCKER       - the Docker engine the AgentForge engine can reach via its socket
                       (with docker compose this is the machine AgentForge runs on).
* REMOTE_DOCKER_TLS  - any Docker host exposing the TLS-protected remote API
                       (tcp://host:2376) authenticated with client certificates.

Release strategy: build the runtime image on the target, stop the previous release,
start the new one, wait for its HEALTHCHECK, and roll back automatically on failure.
"""

from __future__ import annotations

import io
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.core.config import Settings
from app.core.logging import get_logger
from app.pipeline.models import Deployment, ProductSpec
from app.pipeline.workspace import Workspace
from app.stacks.base import Stack

log = get_logger(__name__)

LABEL_APP = "agentforge.app"
LABEL_RUN = "agentforge.run"
LABEL_MANAGED = "agentforge.managed"


class DeployError(RuntimeError):
    pass


def _short(exc: Exception) -> str:
    """One readable line for the UI (docker errors can be long and nested)."""
    text = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
    return text[:300]


class DeployTarget(BaseModel):
    id: str | None = None
    name: str = "Local Docker"
    type: Literal["LOCAL_DOCKER", "REMOTE_DOCKER_TLS"] = "LOCAL_DOCKER"
    docker_host: str | None = None
    public_host: str | None = None
    tls_ca_cert: str | None = None
    tls_client_cert: str | None = None
    tls_client_key: str | None = None
    registry_url: str | None = None
    registry_username: str | None = None
    registry_password: str | None = None

    def redacted(self) -> dict:
        return {"id": self.id, "name": self.name, "type": self.type, "docker_host": self.docker_host}


class DockerDeployer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    # ── connection ──────────────────────────────────────────────────────
    @contextmanager
    def connect(self, target: DeployTarget):
        import docker
        from docker.tls import TLSConfig

        if target.type == "LOCAL_DOCKER":
            try:
                client = docker.from_env(timeout=120)
                client.ping()
            except Exception as exc:  # noqa: BLE001
                raise DeployError(
                    "Cannot reach the local Docker engine. Is Docker running and is "
                    "/var/run/docker.sock mounted into the engine container?"
                ) from exc
            try:
                yield client
            finally:
                client.close()
            return

        if not target.docker_host or not target.docker_host.startswith("tcp://"):
            raise DeployError("Remote targets need docker_host like tcp://203.0.113.10:2376")
        if not (target.tls_ca_cert and target.tls_client_cert and target.tls_client_key):
            raise DeployError("Remote targets need the CA certificate, client certificate and client key")

        with tempfile.TemporaryDirectory(prefix="af-tls-") as tmp:
            paths = {}
            for name, pem in (
                ("ca.pem", target.tls_ca_cert),
                ("cert.pem", target.tls_client_cert),
                ("key.pem", target.tls_client_key),
            ):
                p = Path(tmp) / name
                p.write_text(pem)
                os.chmod(p, 0o600)
                paths[name] = str(p)
            try:
                tls = TLSConfig(
                    client_cert=(paths["cert.pem"], paths["key.pem"]),
                    ca_cert=paths["ca.pem"],
                    verify=True,
                )
                client = docker.DockerClient(base_url=target.docker_host, tls=tls, timeout=120)
                client.ping()
            except Exception as exc:  # noqa: BLE001 - bad certificates, DNS, refused, TLS handshake...
                raise DeployError(f"Cannot connect to {target.docker_host}: {_short(exc)}") from exc
            try:
                yield client
            finally:
                client.close()

    def check(self, target: DeployTarget) -> dict:
        """Connectivity test used by the UI before the user commits to a target."""
        with self.connect(target) as client:
            info = client.info()
            return {
                "ok": True,
                "server_version": info.get("ServerVersion"),
                "os": info.get("OperatingSystem"),
                "containers_running": info.get("ContainersRunning"),
            }

    # ── deploy ──────────────────────────────────────────────────────────
    def deploy(
        self,
        ws: Workspace,
        spec: ProductSpec,
        stack: Stack,
        target: DeployTarget,
        run_id: str,
        host_port: int | None = None,
        on_progress=None,
    ) -> Deployment:
        def progress(msg: str) -> None:
            log.info("deploy.progress", run_id=run_id, msg=msg)
            if on_progress:
                on_progress(msg)

        tag = f"agentforge/{spec.slug}:{run_id[:8]}"
        with self.connect(target) as client:
            progress(f"Building image {tag} on {target.name}")
            image = self._build(client, ws, tag, spec.slug, run_id)

            if target.registry_url:
                tag = self._push(client, image, target, spec.slug, run_id[:8], progress)

            previous = client.containers.list(all=True, filters={"label": f"{LABEL_APP}={spec.slug}"})
            port = host_port or self._existing_port(previous, stack) or self._free_port(client)
            progress(f"Releasing on port {port}")

            for c in previous:
                if c.status == "running":
                    c.stop(timeout=10)

            container = None
            try:
                container = client.containers.run(
                    tag,
                    name=f"af-{spec.slug}-{run_id[:8]}",
                    detach=True,
                    ports={f"{stack.container_port}/tcp": port},
                    restart_policy={"Name": "unless-stopped"},
                    labels={LABEL_APP: spec.slug, LABEL_RUN: run_id, LABEL_MANAGED: "true"},
                    security_opt=["no-new-privileges"],
                    cap_drop=["ALL"],
                    mem_limit="512m",
                    pids_limit=256,
                    volumes=(
                        {f"af-{spec.slug}-data": {"bind": "/data", "mode": "rw"}}
                        if stack.data_volume
                        else None
                    ),
                )
                progress("Waiting for health check")
                self._wait_healthy(container)
            except Exception as exc:
                logs = ""
                if container is not None:
                    try:
                        logs = container.logs(tail=60).decode("utf-8", "replace")
                        container.remove(force=True)
                    except Exception:  # noqa: BLE001
                        pass
                for c in previous:  # roll back
                    try:
                        c.start()
                    except Exception:  # noqa: BLE001
                        pass
                rolled = " Previous release restored." if previous else ""
                raise DeployError(f"Release failed: {exc}.{rolled}\n{logs}".strip()) from exc

            for c in previous:
                try:
                    c.remove(force=True)
                except Exception:  # noqa: BLE001
                    pass

            host = target.public_host or (
                self.settings.local_docker_public_host
                if target.type == "LOCAL_DOCKER"
                else target.docker_host.removeprefix("tcp://").split(":")[0]  # type: ignore[union-attr]
            )
            url = f"http://{host}:{port}"
            progress(f"Live at {url}")
            return Deployment(
                target_id=target.id,
                target_name=target.name,
                image=tag,
                container=container.name,
                url=url,
                port=port,
                status="healthy",
            )

    def _build(self, client, ws: Workspace, tag: str, slug: str, run_id: str):
        from docker.errors import BuildError

        try:
            image, _ = client.images.build(
                fileobj=io.BytesIO(ws.tar_bytes()),
                custom_context=True,
                tag=tag,
                target="runtime",
                rm=True,
                forcerm=True,
                labels={LABEL_APP: slug, LABEL_RUN: run_id},
            )
            return image
        except BuildError as exc:
            logs = "".join(c.get("stream", "") or c.get("error", "") for c in exc.build_log)
            raise DeployError(f"Image build failed:\n{logs[-4000:]}") from exc

    def _push(self, client, image, target: DeployTarget, slug: str, version: str, progress) -> str:
        repo = f"{target.registry_url.rstrip('/')}/{slug}"  # type: ignore[union-attr]
        auth = None
        if target.registry_username:
            auth = {"username": target.registry_username, "password": target.registry_password or ""}
        image.tag(repo, tag=version)
        progress(f"Pushing {repo}:{version}")
        for line in client.images.push(repo, tag=version, auth_config=auth, stream=True, decode=True):
            if "error" in line:
                raise DeployError(f"Registry push failed: {line['error']}")
        return f"{repo}:{version}"

    @staticmethod
    def _existing_port(containers, stack: Stack) -> int | None:
        for c in containers:
            bindings = (c.attrs.get("HostConfig") or {}).get("PortBindings") or {}
            for binding in bindings.get(f"{stack.container_port}/tcp") or []:
                if binding.get("HostPort"):
                    return int(binding["HostPort"])
        return None

    def _free_port(self, client) -> int:
        used: set[int] = set()
        for c in client.containers.list(all=True):
            for bindings in ((c.attrs.get("HostConfig") or {}).get("PortBindings") or {}).values():
                for b in bindings or []:
                    if b.get("HostPort", "").isdigit():
                        used.add(int(b["HostPort"]))
        for port in range(self.settings.deploy_port_range_start, self.settings.deploy_port_range_end + 1):
            if port not in used:
                return port
        raise DeployError("No free port in the configured deploy range")

    def _wait_healthy(self, container) -> None:
        deadline = time.monotonic() + self.settings.deploy_health_timeout_seconds
        while time.monotonic() < deadline:
            container.reload()
            state = container.attrs.get("State", {})
            if state.get("Status") in ("exited", "dead"):
                raise DeployError(f"container exited with code {state.get('ExitCode')}")
            health = (state.get("Health") or {}).get("Status")
            if health == "healthy" or (health is None and state.get("Status") == "running"):
                return
            if health == "unhealthy":
                raise DeployError("container reported unhealthy")
            time.sleep(2)
        raise DeployError("health check timed out")

    def stop(self, target: DeployTarget, slug: str) -> int:
        with self.connect(target) as client:
            containers = client.containers.list(all=True, filters={"label": f"{LABEL_APP}={slug}"})
            for c in containers:
                c.remove(force=True)
            return len(containers)
