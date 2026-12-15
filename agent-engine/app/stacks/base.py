"""A *stack* is a vetted project template the agents build inside.

Agents get creative freedom for application code, but the parts that make an app
safe to ship (Dockerfile, web server config, security middleware, baseline tests)
come from these templates and cannot be overwritten by model output.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from pathlib import Path, PurePosixPath

from app.pipeline.models import ProductSpec


class Stack(ABC):
    name: str
    description: str
    container_port: int
    health_path: str = "/"
    data_volume = False  # True when the app keeps data in /data (gets a persistent volume)
    test_cmd: list[str]
    feature_test_path: str
    allowed_patterns: list[str]  # regexes for model-writable paths
    max_file_bytes = 120_000

    @property
    @abstractmethod
    def protected(self) -> set[str]: ...

    @abstractmethod
    def scaffold(self, spec: ProductSpec) -> dict[str, str]:
        """Files written before any agent runs."""

    @abstractmethod
    def developer_guide(self) -> str: ...

    @abstractmethod
    def tester_guide(self) -> str: ...

    def page_file(self, path: str) -> str:
        raise NotImplementedError

    def page_outline(self, root: Path, max_chars: int) -> str:
        """A compact map of the app's pages for the QA agent ("" when the pages only exist at runtime)."""
        return ""

    # ── path safety ──────────────────────────────────────────────────────
    def normalize(self, path: str) -> str | None:
        p = path.strip().replace("\\", "/").lstrip("/")
        pure = PurePosixPath(p)
        if not p or pure.is_absolute() or ".." in pure.parts or any(
            part.startswith(".") for part in pure.parts
        ):
            return None
        return str(pure)

    def is_writable(self, path: str, *, allow_tests: bool = False) -> bool:
        p = self.normalize(path)
        if p is None or p in self.protected:
            return False
        if allow_tests and p == self.feature_test_path:
            return True
        return any(re.fullmatch(rx, p) for rx in self.allowed_patterns)

    # ── shared deployment artifacts ──────────────────────────────────────
    def spec_json(self, spec: ProductSpec) -> str:
        return json.dumps(
            {
                "app_name": spec.app_name,
                "pages": [{"name": p.name, "path": p.path} for p in spec.pages],
            },
            indent=2,
        )

    def compose_file(self, spec: ProductSpec, host_port: int = 8100) -> str:
        volume = ""
        volumes_root = ""
        if self.data_volume:
            volume = "\n    volumes:\n      - app-data:/data"
            volumes_root = "\nvolumes:\n  app-data:\n"
        return f"""services:
  {spec.slug}:
    build:
      context: .
      target: runtime
    image: agentforge/{spec.slug}:latest
    ports:
      - "{host_port}:{self.container_port}"
    restart: unless-stopped
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    mem_limit: 512m{volume}
{volumes_root}"""

    def k8s_manifest(self, spec: ProductSpec) -> str:
        return f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {spec.slug}
  labels: {{app: {spec.slug}, managed-by: agentforge}}
spec:
  replicas: 2
  selector:
    matchLabels: {{app: {spec.slug}}}
  template:
    metadata:
      labels: {{app: {spec.slug}}}
    spec:
      securityContext:
        runAsNonRoot: true
      containers:
        - name: web
          image: agentforge/{spec.slug}:latest
          ports:
            - containerPort: {self.container_port}
          readinessProbe:
            httpGet: {{path: "{self.health_path}", port: {self.container_port}}}
            periodSeconds: 10
          livenessProbe:
            httpGet: {{path: "{self.health_path}", port: {self.container_port}}}
            periodSeconds: 20
          resources:
            requests: {{cpu: 50m, memory: 64Mi}}
            limits: {{cpu: 500m, memory: 256Mi}}
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {{drop: [ALL]}}
---
apiVersion: v1
kind: Service
metadata:
  name: {spec.slug}
spec:
  selector: {{app: {spec.slug}}}
  ports:
    - port: 80
      targetPort: {self.container_port}
"""


_REGISTRY: dict[str, Stack] = {}


def register(stack: Stack) -> Stack:
    _REGISTRY[stack.name] = stack
    return stack


def get_stack(name: str) -> Stack:
    if not _REGISTRY:
        from app.stacks import fastapi_stack, node_stack, static  # noqa: F401  (registers)
    return _REGISTRY[name]


def stack_catalog() -> str:
    get_stack("static")
    return "\n".join(f"- {s.name}: {s.description}" for s in _REGISTRY.values())
