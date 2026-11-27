"""Korea (KOSPI/KOSDAQ/KONEX) → Yahoo symbols + Hangul names from KRX listings.

Yahoo does not publish a full Korean symbol index. FinanceDataReader's
``StockListing('KRX')`` provides **Code**, **Name** (Korean), and **Market**.

Suffix mapping:

  * ``KOSPI`` → ``.KS``
  * ``KOSDAQ``, ``KOSDAQ GLOBAL``, ``KONEX`` → ``.KQ``

Cached bundle: symbols list + ``name_kr`` map keyed by Yahoo symbol (e.g. ``005930.KS``).
"""
from __future__ import annotations

import asyncio
from typing import Any

from ..cache import get as cache_get
from ..cache import set_ as cache_set


_BUNDLE_CACHE_KEY = "krx:korea_bundle:v2"
_CACHE_TTL_SEC = 24 * 3600


def _yahoo_suffix_for_krx_market(market: Any) -> str | None:
    if market is None:
        return None
    m = str(market).strip().upper()
    if m == "KOSPI":
        return ".KS"
    if m in ("KOSDAQ", "KOSDAQ GLOBAL", "KONEX"):
        return ".KQ"
    return None


def fetch_korea_krx_bundle_sync() -> dict[str, Any] | None:
    """Return ``{"symbols": [...], "name_kr": { "005930.KS": "삼성전자", ... }}`` or None."""
    try:
        import FinanceDataReader as fdr
    except ImportError:
        return None

    try:
        df = fdr.StockListing("KRX")
    except Exception:
        return None

    if df is None or getattr(df, "empty", True):
        return None
    if "Code" not in df.columns or "Market" not in df.columns:
        return None

    syms: set[str] = set()
    name_kr: dict[str, str] = {}

    for _, row in df.iterrows():
        suf = _yahoo_suffix_for_krx_market(row.get("Market"))
        if suf is None:
            continue
        code = str(row.get("Code") or "").strip()
        if not code.isdigit():
            continue
        code = code.zfill(6)
        sym = f"{code}{suf}"
        syms.add(sym)
        raw_nm = row.get("Name")
        if raw_nm is not None:
            nm = str(raw_nm).strip()
            if nm:
                name_kr[sym] = nm

    if not syms:
        return None
    return {"symbols": sorted(syms), "name_kr": name_kr}


def korea_krx_bundle_cached() -> dict[str, Any] | None:
    """Disk-cached KRX bundle. Does not persist empty fetch."""

    hit = cache_get(_BUNDLE_CACHE_KEY)
    if hit is not None:
        return hit  # type: ignore[return-value]
    b = fetch_korea_krx_bundle_sync()
    if b and len(b.get("symbols") or []) > 0:
        cache_set(_BUNDLE_CACHE_KEY, b, ttl=_CACHE_TTL_SEC)
    return b


def korea_yahoo_symbols_cached() -> list[str]:
    b = korea_krx_bundle_cached()
    if not b:
        return []
    return list(b["symbols"])


def korea_krx_name_for_symbol(symbol: str) -> str | None:
    """Hangul (or KRX-local) company name for a Yahoo Korea symbol, from cached KRX."""
    b = korea_krx_bundle_cached()
    if not b:
        return None
    mp = b.get("name_kr") or {}
    return mp.get(symbol.upper().strip())


async def korea_yahoo_symbols() -> list[str]:
    """Async wrapper — FinanceDataReader does blocking HTTP."""
    return await asyncio.to_thread(korea_yahoo_symbols_cached)
