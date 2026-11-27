"""financialdata.net symbol directory — universe source for OTC + international.

Provides the *list of tradeable symbols* (not financials) so the screener
universe for OTC and international markets is discovered from a real directory
instead of hand-maintained files / Wikipedia scrapes. The actual fundamentals
still come from Yahoo (see ``yf_international``). SEC's universe is never sourced
here — that pipeline is untouched.

International symbols already carry Yahoo suffixes (e.g. ``000080.KS``), so they
route through the existing :func:`yf_intl_region` mapping with no translation.

Endpoints return ≤500 records/page; paginate via ``offset``. Lists change
slowly, so results are disk-cached for a day. Every fetch is best-effort: on any
error (including an inactive subscription) it returns an empty list and the
caller falls back to its existing universe sources.
"""
from __future__ import annotations

import httpx

from .. import cache
from ..config import settings

_BASE = "https://financialdata.net/api/v1"
_PAGE = 500
_MAX_PAGES = 200  # safety cap: ≤100k symbols/endpoint
_TTL = 24 * 3600


async def _fetch_all(endpoint: str, symbol_field: str) -> list[str]:
    key = settings.financialdata_api_key.strip()
    if not key:
        return []

    cache_key = f"financialdata:{endpoint}:v1"
    cached = cache.get(cache_key)
    if isinstance(cached, list) and cached:
        return cached

    symbols: list[str] = []
    async with httpx.AsyncClient(timeout=30) as client:
        for page in range(_MAX_PAGES):
            url = f"{_BASE}/{endpoint}?key={key}&offset={page * _PAGE}"
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()
            except Exception:
                break
            # Error payloads come back as a dict (e.g. {"message": ...}).
            if not isinstance(data, list) or not data:
                break
            for rec in data:
                sym = str(rec.get(symbol_field) or "").strip().upper()
                if sym:
                    symbols.append(sym)
            if len(data) < _PAGE:
                break

    out = list(dict.fromkeys(symbols))  # de-dupe, preserve order
    # Only cache a real result — never pin [] (inactive subscription / outage).
    if out:
        cache.set_(cache_key, out, ttl=_TTL)
    return out


async def international_symbols() -> list[str]:
    """All international (Yahoo-suffixed) symbols from the directory."""
    return await _fetch_all("international-stock-symbols", "trading_symbol")


async def otc_symbols() -> list[str]:
    """All US OTC symbols from the directory."""
    return await _fetch_all("otc-symbols", "trading_symbol")
