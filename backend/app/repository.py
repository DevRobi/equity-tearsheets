"""Data-access helpers for the persistent platform layer.

Thin async functions over the ORM so routes/jobs stay readable. Each function
opens its own session unless a caller passes one in.
"""
from __future__ import annotations

import datetime as dt
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import SessionLocal
from .models import FundamentalsRow, IngestState, ScreenRun, TearSheetCache


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _aware(value: dt.datetime | None) -> dt.datetime | None:
    """SQLite round-trips naive datetimes; normalize to UTC-aware."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value


@asynccontextmanager
async def _session(existing: AsyncSession | None):
    if existing is not None:
        yield existing
        return
    async with SessionLocal() as session:
        yield session


# --------------------------------------------------------------------------- #
# Tear sheet cache
# --------------------------------------------------------------------------- #
async def get_cached_tearsheet(
    ticker: str,
    *,
    max_age_seconds: int | None = None,
    session: AsyncSession | None = None,
) -> dict[str, Any] | None:
    ticker = ticker.upper().strip()
    async with _session(session) as s:
        row = await s.get(TearSheetCache, ticker)
        if row is None:
            return None
        if max_age_seconds is not None:
            fetched = _aware(row.fetched_at) or _utcnow()
            if (_utcnow() - fetched).total_seconds() > max_age_seconds:
                return None
        return row.payload


async def get_cached_tearsheet_with_age(
    ticker: str,
    *,
    session: AsyncSession | None = None,
) -> tuple[dict[str, Any] | None, float | None]:
    """Cached payload plus its age in seconds (stale-while-revalidate support)."""
    ticker = ticker.upper().strip()
    async with _session(session) as s:
        row = await s.get(TearSheetCache, ticker)
        if row is None:
            return None, None
        fetched = _aware(row.fetched_at) or _utcnow()
        return row.payload, (_utcnow() - fetched).total_seconds()


async def tearsheet_tickers(
    *,
    session: AsyncSession | None = None,
) -> set[str]:
    """All tickers with a cached tear sheet (used by the ingest sheet budget)."""
    async with _session(session) as s:
        stmt = select(TearSheetCache.ticker)
        return {t for (t,) in (await s.execute(stmt)).all()}


async def upsert_tearsheet(
    ticker: str,
    payload: dict[str, Any],
    *,
    market: str = "sec",
    session: AsyncSession | None = None,
) -> None:
    ticker = ticker.upper().strip()
    async with _session(session) as s:
        row = await s.get(TearSheetCache, ticker)
        if row is None:
            row = TearSheetCache(ticker=ticker)
            s.add(row)
        row.payload = payload
        row.market = market
        row.fetched_at = _utcnow()
        await s.commit()


# --------------------------------------------------------------------------- #
# Fundamentals cache (whole-universe screener rows)
# --------------------------------------------------------------------------- #
async def upsert_fundamentals_row(
    ticker: str,
    market: str,
    row: dict[str, Any],
    *,
    session: AsyncSession | None = None,
) -> None:
    ticker = ticker.upper().strip()
    async with _session(session) as s:
        existing = await s.get(FundamentalsRow, (ticker, market))
        if existing is None:
            existing = FundamentalsRow(ticker=ticker, market=market, row=row)
            s.add(existing)
        else:
            existing.row = row
        existing.updated_at = _utcnow()
        await s.commit()


async def bulk_upsert_fundamentals_rows(
    rows: list[dict[str, Any]],
    market: str,
    *,
    session: AsyncSession | None = None,
) -> int:
    """Upsert many rows in one transaction (write-through after live scans)."""
    now = _utcnow()
    written = 0
    async with _session(session) as s:
        for row in rows:
            ticker = str(row.get("ticker") or "").upper().strip()
            if not ticker:
                continue
            existing = await s.get(FundamentalsRow, (ticker, market))
            if existing is None:
                s.add(FundamentalsRow(ticker=ticker, market=market, row=row, updated_at=now))
            else:
                existing.row = row
                existing.updated_at = now
            written += 1
        await s.commit()
    return written


async def get_fundamentals_rows(
    market: str,
    *,
    session: AsyncSession | None = None,
) -> list[dict[str, Any]]:
    """All cached screener rows for a market (the DB-fast screen path)."""
    async with _session(session) as s:
        stmt = select(FundamentalsRow.row).where(FundamentalsRow.market == market)
        return [r for (r,) in (await s.execute(stmt)).all() if isinstance(r, dict)]


async def fundamentals_market_stats(
    market: str,
    *,
    session: AsyncSession | None = None,
) -> dict[str, Any]:
    async with _session(session) as s:
        stmt = select(
            func.count(FundamentalsRow.ticker),
            func.min(FundamentalsRow.updated_at),
            func.max(FundamentalsRow.updated_at),
        ).where(FundamentalsRow.market == market)
        count, oldest, newest = (await s.execute(stmt)).one()
        return {
            "count": int(count or 0),
            "oldest": _aware(oldest).isoformat() if oldest else None,
            "newest": _aware(newest).isoformat() if newest else None,
        }


async def fundamentals_fresh_tickers(
    market: str,
    *,
    max_age_hours: float,
    session: AsyncSession | None = None,
) -> set[str]:
    """Tickers whose cached row is newer than the refresh window (cron skip set)."""
    cutoff = _utcnow() - dt.timedelta(hours=max_age_hours)
    async with _session(session) as s:
        stmt = select(FundamentalsRow.ticker).where(
            FundamentalsRow.market == market,
            FundamentalsRow.updated_at >= cutoff,
        )
        return {t for (t,) in (await s.execute(stmt)).all()}


async def record_ingest_result(
    ticker: str,
    market: str,
    *,
    ok: bool,
    error: str | None = None,
    session: AsyncSession | None = None,
) -> None:
    ticker = ticker.upper().strip()
    async with _session(session) as s:
        state = await s.get(IngestState, (ticker, market))
        if state is None:
            state = IngestState(ticker=ticker, market=market)
            s.add(state)
        now = _utcnow()
        state.last_attempt_at = now
        if ok:
            state.last_success_at = now
            state.consecutive_failures = 0
            state.last_error = None
        else:
            state.consecutive_failures = (state.consecutive_failures or 0) + 1
            state.last_error = (error or "unknown")[:1000]
        await s.commit()


# --------------------------------------------------------------------------- #
# Screen runs
# --------------------------------------------------------------------------- #
async def create_screen_run(
    strategy: str,
    market: str,
    *,
    params: dict[str, Any] | None = None,
    session: AsyncSession | None = None,
) -> int:
    async with _session(session) as s:
        run = ScreenRun(
            strategy=strategy,
            market=market,
            status="running",
            params=params or {},
            rows=[],
            started_at=_utcnow(),
        )
        s.add(run)
        await s.commit()
        await s.refresh(run)
        return run.id


async def complete_screen_run(
    run_id: int,
    *,
    rows: list[dict[str, Any]],
    universe_size: int | None,
    scanned_size: int | None,
    session: AsyncSession | None = None,
) -> None:
    async with _session(session) as s:
        run = await s.get(ScreenRun, run_id)
        if run is None:
            return
        run.rows = rows
        run.match_count = len(rows)
        run.universe_size = universe_size
        run.scanned_size = scanned_size
        run.status = "complete"
        run.finished_at = _utcnow()
        await s.commit()


async def fail_screen_run(
    run_id: int, *, error: str, session: AsyncSession | None = None
) -> None:
    async with _session(session) as s:
        run = await s.get(ScreenRun, run_id)
        if run is None:
            return
        run.status = "error"
        run.error = error[:2000]
        run.finished_at = _utcnow()
        await s.commit()


def _run_to_dict(run: ScreenRun, *, include_rows: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": run.id,
        "strategy": run.strategy,
        "market": run.market,
        "status": run.status,
        "params": run.params or {},
        "universe_size": run.universe_size,
        "scanned_size": run.scanned_size,
        "match_count": run.match_count,
        "error": run.error,
        "started_at": (_aware(run.started_at) or _utcnow()).isoformat(),
        "finished_at": _aware(run.finished_at).isoformat() if run.finished_at else None,
    }
    if include_rows:
        out["rows"] = run.rows or []
    return out


async def latest_screen_run(
    strategy: str,
    market: str,
    *,
    include_rows: bool = True,
    only_complete: bool = True,
    session: AsyncSession | None = None,
) -> dict[str, Any] | None:
    async with _session(session) as s:
        stmt = (
            select(ScreenRun)
            .where(ScreenRun.strategy == strategy, ScreenRun.market == market)
            .order_by(ScreenRun.started_at.desc())
        )
        if only_complete:
            stmt = stmt.where(ScreenRun.status == "complete")
        run = (await s.execute(stmt.limit(1))).scalar_one_or_none()
        if run is None:
            return None
        return _run_to_dict(run, include_rows=include_rows)


async def list_latest_screen_runs(
    *, session: AsyncSession | None = None
) -> list[dict[str, Any]]:
    """One latest run per (strategy, market), without row payloads."""
    async with _session(session) as s:
        stmt = (
            select(ScreenRun)
            .order_by(ScreenRun.started_at.desc())
        )
        runs = (await s.execute(stmt)).scalars().all()
        seen: set[tuple[str, str]] = set()
        out: list[dict[str, Any]] = []
        for run in runs:
            key = (run.strategy, run.market)
            if key in seen:
                continue
            seen.add(key)
            out.append(_run_to_dict(run, include_rows=False))
        return out


async def prune_screen_runs(
    strategy: str, market: str, *, keep: int = 5, session: AsyncSession | None = None
) -> None:
    """Keep only the most recent ``keep`` runs for a (strategy, market)."""
    async with _session(session) as s:
        stmt = (
            select(ScreenRun.id)
            .where(ScreenRun.strategy == strategy, ScreenRun.market == market)
            .order_by(ScreenRun.started_at.desc())
            .offset(keep)
        )
        stale = [r for r in (await s.execute(stmt)).scalars().all()]
        if stale:
            await s.execute(delete(ScreenRun).where(ScreenRun.id.in_(stale)))
            await s.commit()
