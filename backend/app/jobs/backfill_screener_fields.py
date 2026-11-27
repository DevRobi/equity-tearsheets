"""Enrich cached screener rows from already-cached tear-sheet payloads.

This is a local schema backfill: it performs no SEC, Yahoo, or other network
requests and deliberately preserves each row's existing ``updated_at`` value.
"""
from __future__ import annotations

import asyncio
from typing import Any

from sqlalchemy import and_, select, update
from sqlalchemy.exc import OperationalError

from ..db import SessionLocal, init_db
from ..metrics.cagr import derivable_row_fields
from ..models import FundamentalsRow, TearSheetCache


async def backfill() -> int:
    await init_db()
    updated = 0
    async with SessionLocal() as session:
        markets = list(
            (
                await session.execute(
                    select(TearSheetCache.market).distinct().order_by(TearSheetCache.market)
                )
            ).scalars()
        )

    for market in markets:
        async with SessionLocal() as session:
            stmt = (
                select(
                    FundamentalsRow.ticker,
                    FundamentalsRow.row,
                    TearSheetCache.payload,
                )
                .join(
                    TearSheetCache,
                    and_(
                        TearSheetCache.ticker == FundamentalsRow.ticker,
                        TearSheetCache.market == FundamentalsRow.market,
                    ),
                )
                .where(FundamentalsRow.market == market)
            )
            source_rows = list((await session.execute(stmt)).all())

        pending: list[tuple[str, dict[str, Any]]] = []
        for ticker, stored_row, stored_payload in source_rows:
            payload = stored_payload if isinstance(stored_payload, dict) else {}
            metrics = payload.get("metrics")
            if not isinstance(metrics, dict):
                continue
            quote = payload.get("quote") if isinstance(payload.get("quote"), dict) else {}
            price = quote.get("price")
            if price is None:
                price = (metrics.get("valuation") or {}).get("price")
            additions = derivable_row_fields(metrics, price)
            row = dict(stored_row or {})
            row.update({key: value for key, value in additions.items() if value is not None})
            pending.append((ticker, row))

        for start in range(0, len(pending), 100):
            batch = pending[start : start + 100]
            for attempt in range(30):
                try:
                    async with SessionLocal() as session:
                        for ticker, row in batch:
                            await session.execute(
                                update(FundamentalsRow)
                                .where(
                                    FundamentalsRow.ticker == ticker,
                                    FundamentalsRow.market == market,
                                )
                                .values(row=row)
                            )
                        await session.commit()
                    break
                except OperationalError as exc:
                    if "locked" not in str(exc).lower() or attempt == 29:
                        raise
                    await asyncio.sleep(1.0)
            updated += len(batch)
    return updated


if __name__ == "__main__":
    print(asyncio.run(backfill()))
