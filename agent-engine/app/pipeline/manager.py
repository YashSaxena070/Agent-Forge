"""Runs pipelines in the background and exposes start / resume / retry."""

from __future__ import annotations

import asyncio
import contextlib
from contextlib import AsyncExitStack
from typing import Any

from langgraph.types import Command

from app.core.logging import get_logger
from app.pipeline.graph import Deps, build_graph, set_deps
from app.store.db import ACTIVE, RunStatus

log = get_logger(__name__)


class RunManager:
    def __init__(self, deps: Deps) -> None:
        self.deps = deps
        set_deps(deps)
        self._stack = AsyncExitStack()
        self._graph = None
        self._sem = asyncio.Semaphore(deps.settings.max_concurrent_runs)
        self._tasks: dict[str, asyncio.Task] = {}
        self._cancelling: set[str] = set()

    async def start(self) -> None:
        saver = await self._open_checkpointer()
        self._graph = build_graph().compile(checkpointer=saver)
        await self._recover()

    async def stop(self) -> None:
        for task in list(self._tasks.values()):
            task.cancel()
        for task in list(self._tasks.values()):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        await self._stack.aclose()

    async def _open_checkpointer(self):
        url = self.deps.settings.database_url
        if url.startswith("postgresql"):
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

            conn = url.replace("postgresql+asyncpg://", "postgresql://", 1)
            saver = await self._stack.enter_async_context(AsyncPostgresSaver.from_conn_string(conn))
            await saver.setup()
            return saver
        if url.startswith("sqlite"):
            from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

            path = url.split(":///", 1)[1] if ":///" in url else ":memory:"
            if path != ":memory:":
                path = path.replace("engine.db", "checkpoints.db") if path.endswith("engine.db") else path + ".ckpt"
            return await self._stack.enter_async_context(AsyncSqliteSaver.from_conn_string(path))
        from langgraph.checkpoint.memory import InMemorySaver

        return InMemorySaver()

    def _config(self, run_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": run_id}, "recursion_limit": 200}

    # ── public API ──────────────────────────────────────────────────────
    async def launch(self, run_id: str, prompt: str) -> None:
        self._spawn(run_id, {"run_id": run_id, "prompt": prompt})

    async def resume(self, run_id: str, decision: dict[str, Any]) -> None:
        self._spawn(run_id, Command(resume=decision))

    async def retry(self, run_id: str, hint: str | None = None) -> None:
        """Continue a failed run.

        * crashed / transient error (e.g. LLM rate limit): resume at the step that failed;
        * quality gate exhausted its fix budget: grant a fresh budget and go back to fixing,
          optionally with a hint from the user.
        """
        cfg = self._config(run_id)
        state = await self._graph.aget_state(cfg)  # type: ignore[union-attr]
        if not state.values:
            # stopped before the first step finished: start over
            run = await self.deps.db.get_run(run_id)
            if not run:
                raise RuntimeError("run not found")
            await self.deps.db.update_run(run_id, error=None, status=str(RunStatus.QUEUED))
            await self.deps.bus.emit(run_id, "run.retry", "system", "Starting the run again", None)
            self._spawn(run_id, {"run_id": run_id, "prompt": run.prompt})
            return
        await self.deps.db.update_run(run_id, error=None, status=str(RunStatus.QUEUED))
        if state.next:
            await self.deps.bus.emit(run_id, "run.retry", "system", "Retrying from the last checkpoint", None)
        else:
            report = state.values.get("fix_report", "")
            if hint:
                report = f"{report}\n\nAdditional guidance from the user:\n{hint}"
            await self._graph.aupdate_state(  # type: ignore[union-attr]
                cfg,
                {"fix_iterations": 0, "outcome": "", "error": "", "fix_report": report},
                as_node="apply_feedback",
            )
            await self.deps.bus.emit(run_id, "run.retry", "system", "Retrying with a fresh fix budget", None)
        self._spawn(run_id, None)

    async def cancel(self, run_id: str, timeout: float = 15) -> bool:
        """Stops an executing run. Steps that already finished stay checkpointed, so retry resumes."""
        task = self._tasks.get(run_id)
        if not task or task.done():
            return False
        self._cancelling.add(run_id)
        try:
            task.cancel()
            await asyncio.wait({task}, timeout=timeout)
        finally:
            self._cancelling.discard(run_id)
        return True

    def is_running(self, run_id: str) -> bool:
        task = self._tasks.get(run_id)
        return bool(task and not task.done())

    async def pending_interrupt(self, run_id: str) -> bool:
        state = await self._graph.aget_state(self._config(run_id))  # type: ignore[union-attr]
        return bool(state.next and "approval" in state.next)

    # ── internals ───────────────────────────────────────────────────────
    def _spawn(self, run_id: str, payload: Any) -> None:
        if self.is_running(run_id):
            raise RuntimeError("run is already executing")
        task = asyncio.create_task(self._drive(run_id, payload), name=f"run-{run_id}")
        self._tasks[run_id] = task
        task.add_done_callback(lambda _t: self._tasks.pop(run_id, None))

    async def _drive(self, run_id: str, payload: Any) -> None:
        db, bus = self.deps.db, self.deps.bus
        try:
            async with self._sem:
                async for _ in self._graph.astream(payload, self._config(run_id), stream_mode="updates"):  # type: ignore[union-attr]
                    pass
        except asyncio.CancelledError:
            if run_id in self._cancelling:  # asked for by the user: the API records the outcome
                log.info("run.cancelled", run_id=run_id)
                return
            log.warning("run.interrupted", run_id=run_id)  # engine shutting down: resumed on restart
            raise
        except Exception as exc:  # noqa: BLE001 - surface every failure to the user
            log.exception("run.error", run_id=run_id)
            message = f"{type(exc).__name__}: {exc}"[:2000]
            await db.update_run(run_id, status=str(RunStatus.FAILED), error=message)
            await bus.emit(run_id, "run.error", "system", message, {"retryable": True})
            await bus.emit(run_id, "run.status", "system", "failed", {"status": "failed"})

    async def _recover(self) -> None:
        """Resume runs that were executing when the engine stopped."""
        for run in await self.deps.db.runs_with_status(ACTIVE):
            log.info("run.recover", run_id=run.id, status=run.status)
            state = await self._graph.aget_state(self._config(run.id))  # type: ignore[union-attr]
            await self.deps.bus.emit(run.id, "run.recovered", "system", "Engine restarted; resuming run", None)
            if not state.values:
                self._spawn(run.id, {"run_id": run.id, "prompt": run.prompt})
            else:
                self._spawn(run.id, None)
