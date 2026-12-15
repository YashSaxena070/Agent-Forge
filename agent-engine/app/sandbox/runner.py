"""Runs a generated app's test suite in isolation.

* docker mode (preferred): builds the app's `test` Docker target and runs it in a
  throwaway container with networking disabled and CPU/memory/pids limits.
* subprocess mode (fallback for machines without Docker): runs the tests in a
  temporary copy of the workspace with a scrubbed environment and a timeout.
  This is weaker isolation, so production deployments should use docker mode.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from app.core.config import Settings
from app.core.logging import get_logger
from app.pipeline.models import TestReport
from app.pipeline.workspace import Workspace
from app.stacks.base import Stack

log = get_logger(__name__)

MAX_OUTPUT = 20_000


def summarize(output: str, exit_code: int) -> tuple[int, int]:
    """Return (total, failed) parsed from unittest or pytest output."""
    total = failed = 0
    if m := re.search(r"Ran (\d+) tests?", output):  # unittest
        total = int(m.group(1))
        if fm := re.search(r"FAILED \(([^)]*)\)", output):
            failed = sum(int(n) for n in re.findall(r"(?:failures|errors)=(\d+)", fm.group(1)))
    else:  # pytest summary line, e.g. "3 failed, 9 passed, 1 error in 0.52s"
        counts = dict((k, int(v)) for v, k in re.findall(r"(\d+) (passed|failed|errors?)", output))
        failed = counts.get("failed", 0) + counts.get("error", 0) + counts.get("errors", 0)
        total = failed + counts.get("passed", 0)
    if exit_code != 0 and failed == 0:
        failed = max(1, failed)  # collection/import errors
        total = max(total, 1)
    return total, failed


def _tail(text: str) -> str:
    return text if len(text) <= MAX_OUTPUT else "... [output truncated]\n" + text[-MAX_OUTPUT:]


class SandboxRunner:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._docker = None
        self._mode = settings.sandbox_mode

    def _docker_client(self):
        if self._docker is None:
            import docker

            self._docker = docker.from_env(timeout=60)
            self._docker.ping()
        return self._docker

    def mode(self) -> str:
        if self._mode == "auto":
            try:
                self._docker_client()
                self._mode = "docker"
            except Exception:  # noqa: BLE001 - docker missing or not running
                log.warning("sandbox.docker_unavailable", fallback="subprocess")
                self._mode = "subprocess"
        return self._mode

    async def run_tests(self, ws: Workspace, stack: Stack, run_id: str) -> TestReport:
        started = time.monotonic()
        if self.mode() == "docker":
            exit_code, output = await asyncio.to_thread(self._run_docker, ws, run_id)
            runner = "docker"
        else:
            exit_code, output = await self._run_subprocess(ws, stack)
            runner = "subprocess"
        total, failed = summarize(output, exit_code)
        report = TestReport(
            passed=exit_code == 0,
            total=total,
            failed=failed,
            output=_tail(output),
            runner=runner,
            duration_seconds=round(time.monotonic() - started, 2),
        )
        log.info("sandbox.tests", run_id=run_id, passed=report.passed, total=total, failed=failed, runner=runner)
        return report

    # ── docker ───────────────────────────────────────────────────────────
    def _run_docker(self, ws: Workspace, run_id: str) -> tuple[int, str]:
        import io

        from docker.errors import BuildError, ContainerError

        client = self._docker_client()
        tag = f"agentforge-test/{run_id[:12]}:latest"
        try:
            client.images.build(
                fileobj=io.BytesIO(ws.tar_bytes()),
                custom_context=True,
                tag=tag,
                target="test",
                rm=True,
                forcerm=True,
                pull=False,
            )
        except BuildError as exc:
            logs = "".join(chunk.get("stream", "") or chunk.get("error", "") for chunk in exc.build_log)
            return 1, f"Docker build of the test image failed:\n{logs}"

        container = client.containers.run(
            tag,
            detach=True,
            network_disabled=True,
            mem_limit="512m",
            nano_cpus=1_000_000_000,
            pids_limit=256,
            security_opt=["no-new-privileges"],
            cap_drop=["ALL"],
        )
        try:
            result = container.wait(timeout=self.settings.sandbox_timeout_seconds)
            output = container.logs(stdout=True, stderr=True).decode("utf-8", "replace")
            return int(result.get("StatusCode", 1)), output
        except ContainerError as exc:  # pragma: no cover
            return 1, str(exc)
        except Exception as exc:  # timeout etc.
            return 1, f"Test run aborted: {exc}"
        finally:
            container.remove(force=True)
            try:
                client.images.remove(tag, force=True)
            except Exception:  # noqa: BLE001
                pass

    # ── subprocess ───────────────────────────────────────────────────────
    async def _run_subprocess(self, ws: Workspace, stack: Stack) -> tuple[int, str]:
        tmp = Path(tempfile.mkdtemp(prefix="af-sandbox-"))
        try:
            shutil.copytree(ws.root, tmp / "app", dirs_exist_ok=True)
            env = {
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "HOME": str(tmp),
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONHASHSEED": "0",
                "DATA_DIR": str(tmp / "data"),
                "LANG": "C.UTF-8",
            }
            cmd = [sys.executable if c == "python" else c for c in stack.test_cmd]
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=tmp / "app",
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                preexec_fn=_limit_resources if os.name == "posix" else None,
            )
            try:
                out, _ = await asyncio.wait_for(proc.communicate(), self.settings.sandbox_timeout_seconds)
            except TimeoutError:
                proc.kill()
                return 1, f"Tests timed out after {self.settings.sandbox_timeout_seconds}s"
            return proc.returncode or 0, out.decode("utf-8", "replace")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def _limit_resources() -> None:  # pragma: no cover - runs in child process
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))  # 1 GiB address space
    resource.setrlimit(resource.RLIMIT_CPU, (240, 240))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50 << 20, 50 << 20))
    os.setsid()
