"""Database URLs for the engine.

Two forms are accepted for DATABASE_URL:

* a SQLAlchemy URL (``postgresql+asyncpg://...``, ``sqlite+aiosqlite://...``), used as given;
* a plain Postgres URL as hosted providers hand it out (Neon, Supabase, RDS...):
  ``postgresql://user:pass@host/neondb?sslmode=require``. That URL is shared with the backend, whose
  migrations need a database of their own, so the engine uses a sibling database on the same server
  (ENGINE_DATABASE_NAME, default ``agentforge_engine``) and creates it on first start.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# libpq options asyncpg does not take as keywords: TLS is mapped to `ssl`, the rest is not needed.
_LIBPQ_ONLY = {"sslmode", "channel_binding", "sslrootcert", "sslcert", "sslkey", "options", "gssencmode"}


@dataclass(frozen=True)
class EngineDb:
    sqlalchemy_url: str  # for SQLAlchemy (asyncpg / aiosqlite)
    libpq_url: str | None  # for psycopg (LangGraph checkpoints), None for SQLite
    admin_url: str | None  # where to CREATE DATABASE from, when the engine owns a sibling database
    name: str | None  # that sibling database


def is_plain_postgres(url: str) -> bool:
    return url.startswith(("postgres://", "postgresql://"))


def resolve(url: str, engine_database: str = "agentforge_engine") -> EngineDb:
    if url.startswith("sqlite"):
        return EngineDb(url, None, None, None)
    if not is_plain_postgres(url):  # postgresql+asyncpg://... : the operator chose the database
        libpq = "postgresql://" + url.split("://", 1)[1]
        return EngineDb(url, libpq, None, None)

    parts = urlsplit(url.replace("postgres://", "postgresql://", 1))
    shared = parts.path.lstrip("/") or "postgres"
    name = engine_database or shared
    libpq = urlunsplit((parts.scheme, parts.netloc, f"/{name}", parts.query, ""))

    query = dict(parse_qsl(parts.query))
    asyncpg_query = {k: v for k, v in query.items() if k not in _LIBPQ_ONLY}
    sslmode = query.get("sslmode")
    if sslmode and sslmode != "disable":
        asyncpg_query["ssl"] = "require" if sslmode in ("allow", "prefer", "require") else sslmode
    sqlalchemy = urlunsplit(("postgresql+asyncpg", parts.netloc, f"/{name}", urlencode(asyncpg_query), ""))
    admin = urlunsplit(("postgresql", parts.netloc, f"/{shared}", parts.query, ""))
    return EngineDb(sqlalchemy, libpq, admin if name != shared else None, name if name != shared else None)


async def ensure_database(db: EngineDb) -> bool:
    """Create the engine's own database on a hosted server if it is not there yet. True if created."""
    if not db.admin_url or not db.name:
        return False
    import psycopg

    async with await psycopg.AsyncConnection.connect(db.admin_url, autocommit=True) as conn:
        found = await (await conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db.name,))).fetchone()
        if found:
            return False
        await conn.execute(f'CREATE DATABASE "{db.name.replace(chr(34), "")}"')
        return True
