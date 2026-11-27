"""Async SQLAlchemy engine, session factory, and Base.

The database is the durable layer for the platform:
  * cached tear sheets (so we don't hit SEC/Yahoo on every page load)
  * materialized screen runs (so the Screens tab loads instantly)
  * user accounts and per-account data (portfolio, watchlist, etc.)

Defaults to a local SQLite file. Point ``DATABASE_URL`` at Postgres for scale;
the ORM code is identical because we use the async SQLAlchemy API throughout.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from .config import settings


class Base(DeclarativeBase):
    pass


def _ensure_sqlite_dir(url: str) -> None:
    """SQLite needs its parent directory to exist before first connect."""
    marker = "sqlite+aiosqlite:///"
    if url.startswith(marker):
        rel = url[len(marker):]
        if rel and rel != ":memory:":
            Path(rel).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)


_ensure_sqlite_dir(settings.database_url)

_IS_SQLITE = settings.database_url.startswith("sqlite")

engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,
    future=True,
    connect_args={"timeout": 30} if _IS_SQLITE else {},
)


if _IS_SQLITE:
    @event.listens_for(engine.sync_engine, "connect")
    def _configure_sqlite(dbapi_connection, _connection_record) -> None:
        """Allow concurrent readers and patiently serialize short write commits."""
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()


SessionLocal = async_sessionmaker(
    engine,
    expire_on_commit=False,
    class_=AsyncSession,
)


async def init_db() -> None:
    """Create tables if they do not exist (dev-friendly bootstrap).

    For production migrations, layer Alembic on top of these models; the
    metadata here is the single source of truth either way.

    Tolerates the "table already exists" race that ``uvicorn --reload`` can
    trigger when overlapping worker processes run ``create_all`` against the
    same SQLite file concurrently — that benign race must never crash startup
    (a failed lifespan makes the API 500 every request).
    """
    # Import models so they register on Base.metadata before create_all.
    from . import models  # noqa: F401

    from sqlalchemy.exc import OperationalError

    try:
        async with engine.begin() as conn:
            await conn.run_sync(
                lambda c: Base.metadata.create_all(c, checkfirst=True)
            )
    except OperationalError as exc:
        if "already exists" not in str(exc).lower():
            raise

    await _migrate_sqlite_columns()


async def _migrate_sqlite_columns() -> None:
    """Add columns introduced after first deploy (SQLite has no ALTER IF NOT EXISTS)."""
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError

    url = settings.database_url
    if not url.startswith("sqlite"):
        return
    alters = [
        "ALTER TABLE portfolio_positions ADD COLUMN thesis TEXT",
        "ALTER TABLE portfolio_positions ADD COLUMN rating INTEGER DEFAULT 0",
        "ALTER TABLE portfolio_positions ADD COLUMN tag VARCHAR(64)",
        "ALTER TABLE portfolio_positions ADD COLUMN added_at INTEGER",
        "ALTER TABLE portfolio_positions ADD COLUMN added_price FLOAT",
        "ALTER TABLE portfolio_positions ADD COLUMN sort_order INTEGER DEFAULT 0",
    ]
    async with engine.begin() as conn:
        for stmt in alters:
            try:
                await conn.execute(text(stmt))
            except OperationalError:
                pass


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency that yields a request-scoped async session."""
    async with SessionLocal() as session:
        yield session
