"""Persistence for runs and their event timeline (PostgreSQL in production, SQLite locally)."""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso(dt: datetime | None) -> str | None:
    """ISO-8601 with an explicit UTC offset (SQLite returns naive datetimes)."""
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).isoformat()


class RunStatus(enum.StrEnum):
    QUEUED = "queued"
    PLANNING = "planning"
    DESIGNING = "designing"
    CODING = "coding"
    TESTING = "testing"
    FIXING = "fixing"
    SECURING = "securing"
    REVIEWING = "reviewing"
    PACKAGING = "packaging"
    AWAITING_APPROVAL = "awaiting_approval"
    DEPLOYING = "deploying"
    DEPLOYED = "deployed"
    COMPLETED = "completed"  # finished without deployment (download only)
    FAILED = "failed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"  # stopped by the user; can be resumed with retry


ACTIVE = {
    RunStatus.QUEUED,
    RunStatus.PLANNING,
    RunStatus.DESIGNING,
    RunStatus.CODING,
    RunStatus.TESTING,
    RunStatus.FIXING,
    RunStatus.SECURING,
    RunStatus.REVIEWING,
    RunStatus.PACKAGING,
    RunStatus.DEPLOYING,
}
TERMINAL = {RunStatus.DEPLOYED, RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.REJECTED, RunStatus.CANCELLED}


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON}


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[str] = mapped_column(String(64), index=True)
    owner_email: Mapped[str] = mapped_column(String(320))
    organization_id: Mapped[str | None] = mapped_column(String(36), index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), index=True)
    prompt: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default=RunStatus.QUEUED, index=True)
    app_name: Mapped[str | None] = mapped_column(String(200))
    stack: Mapped[str | None] = mapped_column(String(32))
    spec: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    test_report: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    security_report: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    review: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    deployment: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    usage: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "ownerId": self.owner_id,
            "organizationId": self.organization_id,
            "projectId": self.project_id,
            "prompt": self.prompt,
            "status": self.status,
            "appName": self.app_name,
            "stack": self.stack,
            "spec": self.spec,
            "testReport": self.test_report,
            "securityReport": self.security_report,
            "review": self.review,
            "deployment": self.deployment,
            "usage": self.usage or {},
            "error": self.error,
            "createdAt": iso(self.created_at),
            "updatedAt": iso(self.updated_at),
        }


class RunEvent(Base):
    __tablename__ = "run_events"
    __table_args__ = (Index("ix_run_events_run_seq", "run_id", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    type: Mapped[str] = mapped_column(String(64))
    agent: Mapped[str] = mapped_column(String(32))
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "runId": self.run_id,
            "ts": iso(self.ts),
            "type": self.type,
            "agent": self.agent,
            "message": self.message,
            "data": self.data,
        }


class LlmCredential(Base):
    """A user's own model provider and API key (bring your own key). The key is stored encrypted."""

    __tablename__ = "llm_credentials"

    owner_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    slot: Mapped[str] = mapped_column(String(16), primary_key=True)  # "main" (every agent) or "planning"
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(200))
    base_url: Mapped[str | None] = mapped_column(String(500))
    api_key_enc: Mapped[str | None] = mapped_column(Text)
    key_hint: Mapped[str | None] = mapped_column(String(32))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Database:
    def __init__(self, url: str) -> None:
        from app.store.dburl import resolve

        url = resolve(url).sqlalchemy_url if url.startswith(("postgres://", "postgresql://")) else url
        # recycle before hosted poolers / idle timeouts (Neon closes idle connections) cut them
        kwargs: dict[str, Any] = {"pool_pre_ping": True, "pool_recycle": 240}
        if url.startswith("sqlite"):
            kwargs = {"connect_args": {"timeout": 30}}
        self.engine: AsyncEngine = create_async_engine(url, **kwargs)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False, class_=AsyncSession)

    async def create_all(self) -> None:
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def dispose(self) -> None:
        await self.engine.dispose()

    # ── runs ────────────────────────────────────────────────────────────
    async def create_run(self, **fields: Any) -> Run:
        async with self.sessions() as s:
            run = Run(**fields)
            s.add(run)
            await s.commit()
            return run

    async def get_run(self, run_id: str) -> Run | None:
        async with self.sessions() as s:
            return await s.get(Run, run_id)

    async def list_runs(self, owner_id: str, project_id: str | None = None, limit: int = 100) -> list[Run]:
        async with self.sessions() as s:
            q = select(Run).where(Run.owner_id == owner_id)
            if project_id:
                q = q.where(Run.project_id == project_id)
            q = q.order_by(Run.created_at.desc()).limit(limit)
            return list((await s.scalars(q)).all())

    async def runs_with_status(self, statuses: set[RunStatus]) -> list[Run]:
        async with self.sessions() as s:
            return list((await s.scalars(select(Run).where(Run.status.in_([str(x) for x in statuses])))).all())

    async def update_run(self, run_id: str, **fields: Any) -> None:
        fields["updated_at"] = utcnow()
        if fields.get("status"):
            from app.core.metrics import metrics, safely

            safely(metrics().status_changed, run_id, str(fields["status"]))
        async with self.sessions() as s:
            await s.execute(update(Run).where(Run.id == run_id).values(**fields))
            await s.commit()

    async def add_usage(self, run_id: str, agent: str, input_tokens: int, output_tokens: int) -> None:
        async with self.sessions() as s:
            run = await s.get(Run, run_id)
            if not run:
                return
            usage = dict(run.usage or {})
            entry = dict(usage.get(agent) or {"calls": 0, "input": 0, "output": 0})
            entry["calls"] += 1
            entry["input"] += input_tokens
            entry["output"] += output_tokens
            usage[agent] = entry
            run.usage = usage
            await s.commit()

    async def delete_run(self, run_id: str) -> None:
        async with self.sessions() as s:
            run = await s.get(Run, run_id)
            if run:
                await s.delete(run)
                await s.commit()

    # ── events ──────────────────────────────────────────────────────────
    async def add_event(self, run_id: str, type: str, agent: str, message: str, data: dict | None) -> RunEvent:
        async with self.sessions() as s:
            ev = RunEvent(run_id=run_id, type=type, agent=agent, message=message, data=data)
            s.add(ev)
            await s.commit()
            return ev

    async def events_after(self, run_id: str, after_id: int = 0) -> list[RunEvent]:
        async with self.sessions() as s:
            q = select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.id > after_id).order_by(RunEvent.id)
            return list((await s.scalars(q)).all())

    # ── users' own model keys ───────────────────────────────────────────
    async def llm_credentials(self, owner_id: str) -> dict[str, LlmCredential]:
        async with self.sessions() as s:
            rows = await s.scalars(select(LlmCredential).where(LlmCredential.owner_id == owner_id))
            return {r.slot: r for r in rows.all()}

    async def put_llm_credential(self, owner_id: str, slot: str, **fields: Any) -> LlmCredential:
        async with self.sessions() as s:
            row = await s.get(LlmCredential, (owner_id, slot))
            if row is None:
                row = LlmCredential(owner_id=owner_id, slot=slot, **fields)
                s.add(row)
            else:
                for k, v in fields.items():
                    setattr(row, k, v)
                row.updated_at = utcnow()
            await s.commit()
            return row

    async def delete_llm_credential(self, owner_id: str, slot: str) -> bool:
        async with self.sessions() as s:
            row = await s.get(LlmCredential, (owner_id, slot))
            if row is None:
                return False
            await s.delete(row)
            await s.commit()
            return True
