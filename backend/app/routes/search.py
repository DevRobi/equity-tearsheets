"""Ticker search: SEC EDGAR registry plus Yahoo Finance (Korea / Japan / EU suffixes)."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Query

from ..sources import sec
from ..sources.yf_international import search_yahoo_intl_candidates

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("")
async def search(q: str = Query("", min_length=0, max_length=40), limit: int = 10) -> dict[str, Any]:
    q = (q or "").strip()
    # Reserve a few slots for Yahoo intl hits when the query may match abroad (e.g. "Toyota" → 7203.T).
    sec_cap = max(1, limit - 3) if len(q) >= 2 else limit
    sec_results = await sec.search_tickers(q, limit=sec_cap)
    merged: list[dict[str, Any]] = list(sec_results)
    sec_tickers = {r["ticker"] for r in sec_results}
    merged_keys = {r["ticker"] for r in merged}

    if len(q) >= 2:
        yahoo_hits = await asyncio.to_thread(search_yahoo_intl_candidates, q, limit)
        for hit in yahoo_hits:
            if len(merged) >= limit:
                break
            t = hit["ticker"]
            if t in sec_tickers or t in merged_keys:
                continue
            merged_keys.add(t)
            name = hit["name"]
            if hit.get("exchange_hint"):
                name = f"{name} ({hit['exchange_hint']})"
            merged.append({"ticker": t, "cik": 0, "cik_str": "", "name": name})

    return {"query": q, "results": merged[:limit]}
