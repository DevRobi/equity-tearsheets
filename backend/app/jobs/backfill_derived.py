"""Backfill derived metrics onto existing screener rows — no network calls.

Recomputes windowed growth/share-buyback fields and derivable ratios (P/S, EV/Sales, EV/FCF,
EBITDA margin, ROCE, asset turnover, leverage/liquidity ratios, dividend yield,
payout, revenue YoY, Graham) from each ticker's already-cached tear sheet and
merges them into ``fundamentals_rows``. Use this after the row schema gains
fields so you don't have to re-crawl Yahoo/SEC.

    python -m app.jobs.backfill_derived              # all markets
    python -m app.jobs.backfill_derived --market kr,jp,ca,eu,otc
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from sqlalchemy import select

from ..db import SessionLocal, init_db
from ..metrics.cagr import derivable_row_fields
from ..models import FundamentalsRow, TearSheetCache

log = logging.getLogger("valueline.backfill")


async def backfill(markets: list[str] | None) -> None:
    updated = 0
    skipped = 0
    async with SessionLocal() as s:
        stmt = select(FundamentalsRow)
        if markets:
            stmt = stmt.where(FundamentalsRow.market.in_(markets))
        rows = (await s.execute(stmt)).scalars().all()
        log.info("scanning %d rows", len(rows))
        for fr in rows:
            sheet = await s.get(TearSheetCache, fr.ticker)
            if sheet is None or not isinstance(sheet.payload, dict):
                skipped += 1
                continue
            metrics = sheet.payload.get("metrics") or {}
            if not metrics.get("annual"):
                skipped += 1
                continue
            price = (metrics.get("valuation") or {}).get("price")
            extra = derivable_row_fields(metrics, price)
            merged = dict(fr.row or {})
            merged.update(extra)
            fr.row = merged
            updated += 1
            if updated % 500 == 0:
                await s.commit()
                log.info("committed %d", updated)
        await s.commit()
    log.info("done: updated=%d skipped(no sheet)=%d", updated, skipped)


async def _main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Backfill derived row metrics from cached sheets.")
    parser.add_argument("--market", default="", help="Comma list (default: all markets).")
    ns = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    markets = [m.strip() for m in ns.market.split(",") if m.strip()] or None
    await init_db()
    await backfill(markets)


if __name__ == "__main__":
    asyncio.run(_main(sys.argv[1:]))
