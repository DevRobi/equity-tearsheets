"""Finnhub client (free tier).

Used for live market data: quotes, company profiles, peers, basic metrics,
and news. Finnhub's free plan only supports US exchanges and limits to
~60 req/min - fine for a single-user local dev setup.

Where Finnhub can supply prices (candles, 52-week highs/lows via metrics),
we prefer it over yfinance; SEC remains the source for all filed
fundamentals.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from ..cache import TTL_PRICES, TTL_PROFILE, TTL_QUOTE, amemoize, get as cache_get, set_ as cache_set
from ..config import settings

BASE = "https://finnhub.io/api/v1"

# Set when Finnhub answers /stock/candle with 401/403 (not on the free plan).
_CANDLES_BLOCKED_KEY = "finnhub:candles_blocked"
_CANDLES_BLOCKED_TTL = 24 * 3600


def _params(**kw: Any) -> dict[str, Any]:
    kw["token"] = settings.finnhub_api_key
    return kw


async def _get(path: str, **params: Any) -> Any:
    if not settings.finnhub_api_key:
        return None
    url = f"{BASE}{path}"
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(url, params=_params(**params))
        if r.status_code >= 400:
            return None
        return r.json()


async def quote(ticker: str) -> dict[str, Any] | None:
    async def _fetch() -> dict[str, Any] | None:
        return await _get("/quote", symbol=ticker.upper())

    return await amemoize(f"finnhub:quote:{ticker.upper()}", _fetch, ttl=TTL_QUOTE)


async def profile(ticker: str) -> dict[str, Any] | None:
    async def _fetch() -> dict[str, Any] | None:
        return await _get("/stock/profile2", symbol=ticker.upper())

    return await amemoize(f"finnhub:profile:{ticker.upper()}", _fetch, ttl=TTL_PROFILE)


async def peers(ticker: str) -> list[str]:
    async def _fetch() -> list[str]:
        data = await _get("/stock/peers", symbol=ticker.upper())
        return data or []

    return await amemoize(f"finnhub:peers:{ticker.upper()}", _fetch, ttl=TTL_PROFILE)


async def metrics(ticker: str) -> dict[str, Any] | None:
    async def _fetch() -> dict[str, Any] | None:
        return await _get("/stock/metric", symbol=ticker.upper(), metric="all")

    return await amemoize(f"finnhub:metrics:{ticker.upper()}", _fetch, ttl=TTL_PROFILE)


async def news(ticker: str, from_date: str, to_date: str) -> list[dict[str, Any]]:
    async def _fetch() -> list[dict[str, Any]]:
        data = await _get(
            "/company-news",
            symbol=ticker.upper(),
            **{"from": from_date, "to": to_date},
        )
        return data or []

    return await amemoize(
        f"finnhub:news:{ticker.upper()}:{from_date}:{to_date}",
        _fetch,
        ttl=TTL_QUOTE * 10,
    )


# --- Price history & ranges (prefer over yfinance when API key is set) ---


_PERIOD_DAYS: dict[str, int] = {
    "1mo": 32,
    "3mo": 96,
    "6mo": 190,
    "ytd": 400,
    "1y": 370,
    "5y": 5 * 370,
    "10y": 10 * 370,
    "max": 40 * 370,
}


async def _stock_candles_daily(ticker: str, from_ts: int, to_ts: int) -> list[tuple[date, float]]:
    """Daily adjusted closes (Finnhub ``c`` series is split-adjusted)."""
    if not settings.finnhub_api_key:
        return []
    data = await _get("/stock/candle", symbol=ticker.upper(), resolution="D", **{"from": from_ts, "to": to_ts})
    if not data or data.get("s") != "ok":
        return []
    out: list[tuple[date, float]] = []
    for ts, c in zip(data.get("t") or [], data.get("c") or []):
        try:
            td = datetime.fromtimestamp(int(ts), tz=timezone.utc).date()
            out.append((td, float(c)))
        except Exception:
            continue
    out.sort(key=lambda x: x[0])
    return out


async def price_history(ticker: str, period: str = "5y") -> list[dict[str, Any]]:
    """OHLCV series in the same shape as :mod:`app.sources.yf`."""
    if not settings.finnhub_api_key or cache_get(_CANDLES_BLOCKED_KEY):
        return []
    cache_key = f"finnhub:prices:{ticker.upper()}:{period}"
    hit = cache_get(cache_key)
    if hit is not None and len(hit) > 0:
        return hit
    days = _PERIOD_DAYS.get(period, _PERIOD_DAYS["5y"])
    to_ts = int(datetime.now(timezone.utc).timestamp())
    from_ts = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
    params = _params(symbol=ticker.upper(), resolution="D", **{"from": from_ts, "to": to_ts})
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get(f"{BASE}/stock/candle", params=params)
    except httpx.HTTPError:
        return []
    if r.status_code in (401, 403):
        # The free plan doesn't include candles. Remember that, so every chart
        # doesn't pay a ~1s round trip before falling back to Yahoo.
        cache_set(_CANDLES_BLOCKED_KEY, True, ttl=_CANDLES_BLOCKED_TTL)
        return []
    data = r.json() if r.status_code < 400 else None
    if not data or data.get("s") != "ok":
        return []
    rows: list[dict[str, Any]] = []
    for ts, o, h, low_v, c, v in zip(
        data.get("t") or [],
        data.get("o") or [],
        data.get("h") or [],
        data.get("l") or [],
        data.get("c") or [],
        data.get("v") or [],
    ):
        try:
            d = datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")
            rows.append(
                {
                    "date": d,
                    "open": float(o) if o == o else None,
                    "high": float(h) if h == h else None,
                    "low": float(low_v) if low_v == low_v else None,
                    "close": float(c) if c == c else None,
                    "volume": int(v) if v == v else None,
                }
            )
        except Exception:
            continue
    if len(rows) > 0:
        cache_set(cache_key, rows, ttl=TTL_PRICES)
    return rows


async def _adj_close_on_or_before_impl(ticker: str, period_ends: list[str]) -> dict[str, float]:
    if not settings.finnhub_api_key or not period_ends:
        return {}
    parsed: list[tuple[str, date]] = []
    for e in period_ends:
        try:
            d = datetime.fromisoformat(e.replace("Z", "+00:00")).date()
            parsed.append((e, d))
        except Exception:
            continue
    if not parsed:
        return {}
    start_d = min(d for _, d in parsed) - timedelta(days=21)
    end_d = date.today()
    from_ts = int(datetime.combine(start_d, datetime.min.time(), tzinfo=timezone.utc).timestamp())
    to_ts = int(datetime.combine(end_d, datetime.max.time(), tzinfo=timezone.utc).timestamp())
    closes = await _stock_candles_daily(ticker, from_ts, to_ts)
    if not closes:
        return {}
    out: dict[str, float] = {}
    for end_s, end_d in parsed:
        last_px: float | None = None
        for d, v in closes:
            if d <= end_d:
                last_px = v
        if last_px is not None and last_px > 0:
            out[end_s] = last_px
    return out


async def adj_close_on_or_before(ticker: str, period_ends: list[str]) -> dict[str, float]:
    """Like :func:`app.sources.yf.adj_close_on_or_before` but from Finnhub candles."""
    if not period_ends:
        return {}
    key = "|".join(sorted(set(period_ends)))
    digest = hashlib.sha256(key.encode()).hexdigest()[:16]
    cache_key = f"finnhub:fyclose:{ticker.upper()}:{digest}"
    hit = cache_get(cache_key)
    if hit is not None and len(hit) > 0:
        return hit
    value = await _adj_close_on_or_before_impl(ticker, period_ends)
    if len(value) > 0:
        cache_set(cache_key, value, ttl=TTL_PRICES)
    return value


async def fifty_two_week(ticker: str) -> tuple[float | None, float | None]:
    """52-week low, high from ``/stock/metric`` when available."""
    if not settings.finnhub_api_key:
        return None, None
    cache_key = f"finnhub:52w:{ticker.upper()}"
    hit = cache_get(cache_key)
    if hit is not None and isinstance(hit, tuple) and len(hit) == 2:
        return hit[0], hit[1]
    m = await metrics(ticker)
    if not m or not isinstance(m, dict):
        return None, None
    block = m.get("metric")
    if not isinstance(block, dict):
        block = m
    lo = block.get("52WeekLow")
    hi = block.get("52WeekHigh")
    if lo is None:
        lo = block.get("week52Low")
    if hi is None:
        hi = block.get("week52High")
    try:
        lf = float(lo) if lo is not None else None
        hf = float(hi) if hi is not None else None
    except (TypeError, ValueError):
        return None, None
    if lf is None or hf is None or lf <= 0 or hf <= 0:
        return None, None
    cache_set(cache_key, (lf, hf), ttl=TTL_PROFILE)
    return lf, hf
