"""yfinance adapter.

Used when Finnhub is not configured or does not return a field: intraday
fallbacks (last price, shares), dividend calendars and yfinance-only company
metadata, plus a fallback OHLC/52w source. Finnhub is preferred for prices when
``FINNHUB_API_KEY`` is set (see :mod:`app.sources.finnhub`). Financial
statement line items come from SEC EDGAR XBRL. International tickers
(Korea/Japan/EU suffixes) use :mod:`app.sources.yf_international` instead.
"""
from __future__ import annotations

import hashlib
import math
from datetime import date, datetime, timedelta
from typing import Any

import yfinance as yf

from ..cache import TTL_PRICES, TTL_PROFILE, get as cache_get, memoize, set_ as cache_set


def _price_history(ticker: str, period: str) -> list[dict[str, Any]]:
    try:
        t = yf.Ticker(ticker)
        df = t.history(period=period, interval="1d", auto_adjust=False)
        if df is None or df.empty:
            return []
        out: list[dict[str, Any]] = []
        for ts, row in df.iterrows():
            out.append(
                {
                    "date": ts.strftime("%Y-%m-%d"),
                    "open": float(row["Open"]) if row["Open"] == row["Open"] else None,
                    "high": float(row["High"]) if row["High"] == row["High"] else None,
                    "low": float(row["Low"]) if row["Low"] == row["Low"] else None,
                    "close": float(row["Close"]) if row["Close"] == row["Close"] else None,
                    "volume": int(row["Volume"]) if row["Volume"] == row["Volume"] else None,
                }
            )
        return out
    except Exception:
        return []


def price_history(ticker: str, period: str = "5y") -> list[dict[str, Any]]:
    """Daily OHLC, but never cache an empty result.

    The generic memoizer treats ``[]`` as a hit, so a rate-limited/failed Yahoo
    fetch would blank the price chart for the full TTL even after Yahoo
    recovers. Skip caching empties so the next request retries.
    """
    cache_key = f"yf:prices:{ticker.upper()}:{period}"
    hit = cache_get(cache_key)
    if hit:
        return hit
    value = _price_history(ticker, period)
    if value:
        cache_set(cache_key, value, ttl=TTL_PRICES)
    return value


def _adj_close_on_or_before(ticker: str, period_ends: list[str]) -> dict[str, float]:
    """Map each fiscal period-end date to split/dividend-adjusted close on the
    last trading day on or before that date (aligns with split-adjusted share counts
    from filings when building historical market cap)."""
    if not period_ends:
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
    try:
        t = yf.Ticker(ticker)
        df = t.history(
            start=start_d.isoformat(),
            end=end_d.isoformat(),
            interval="1d",
            auto_adjust=True,
        )
        if df is None or df.empty:
            return {}
    except Exception:
        return {}

    # Normalize index to date (timezone-aware timestamps from yfinance).
    closes: list[tuple[date, float]] = []
    for ts, row in df.iterrows():
        c = row.get("Close")
        if c is None or c != c:
            continue
        td = ts.to_pydatetime().date() if hasattr(ts, "to_pydatetime") else ts.date()
        closes.append((td, float(c)))
    if not closes:
        return {}

    closes.sort(key=lambda x: x[0])
    out: dict[str, float] = {}
    for end_s, end_d in parsed:
        last_px: float | None = None
        for d, v in closes:
            if d <= end_d:
                last_px = v
        if last_px is not None and last_px > 0:
            out[end_s] = last_px
    return out


def adj_close_on_or_before(ticker: str, period_ends: list[str]) -> dict[str, float]:
    """Cached by ticker and the set of fiscal ends (for tear-sheet market-cap CAGR).

    Never cache an empty result: the generic memoizer treats ``{}`` as a hit on the
    next call (``{} is not None``), which permanently locks in a failed Yahoo fetch.
    """
    if not period_ends:
        return {}
    key = "|".join(sorted(set(period_ends)))
    digest = hashlib.sha256(key.encode()).hexdigest()[:16]
    cache_key = f"yf:fyclose:v2:{ticker.upper()}:{digest}"
    hit = cache_get(cache_key)
    if hit is not None and len(hit) > 0:
        return hit
    value = _adj_close_on_or_before(ticker, period_ends)
    if len(value) > 0:
        cache_set(cache_key, value, ttl=TTL_PRICES)
    return value


def _dividend_dps_per_fy_window(ticker: str, period_ends: list[str]) -> dict[str, float]:
    """Sum Yahoo split-adjusted dividends per share in each (prev_end, fy_end] window.

    Used when SEC ``dividends_paid`` facts are absent (some issuers omit them in
    companyfacts despite paying dividends).
    """
    if not period_ends:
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
    parsed.sort(key=lambda x: x[1])
    try:
        t = yf.Ticker(ticker)
        div = t.dividends
        if div is None or div.empty:
            return {}
    except Exception:
        return {}

    out: dict[str, float] = {}
    for i, (end_s, end_d) in enumerate(parsed):
        start_d = parsed[i - 1][1] if i > 0 else date(1900, 1, 1)
        total = 0.0
        for ts, amt in div.items():
            dd = ts.to_pydatetime().date() if hasattr(ts, "to_pydatetime") else ts.date()
            if start_d < dd <= end_d:
                try:
                    total += float(amt)
                except Exception:
                    continue
        if total > 0:
            out[end_s] = total
    return out


def dividend_dps_per_fy_window(ticker: str, period_ends: list[str]) -> dict[str, float]:
    """Like :func:`adj_close_on_or_before`, do not persist empty maps."""
    if not period_ends:
        return {}
    key = "|".join(sorted(set(period_ends)))
    digest = hashlib.sha256(key.encode()).hexdigest()[:16]
    cache_key = f"yf:fydiv:v2:{ticker.upper()}:{digest}"
    hit = cache_get(cache_key)
    if hit is not None and len(hit) > 0:
        return hit
    value = _dividend_dps_per_fy_window(ticker, period_ends)
    if len(value) > 0:
        cache_set(cache_key, value, ttl=TTL_PROFILE)
    return value


def trailing_dividend_dps_from_series(
    dividends: Any,
    *,
    as_of: date | None = None,
) -> float | None:
    """Sum split-adjusted DPS with ex-dates in the trailing 365 days."""
    if dividends is None:
        return None
    try:
        items = dividends.items()
    except AttributeError:
        try:
            items = iter(dividends)
        except TypeError:
            return None

    end = as_of or date.today()
    start = end - timedelta(days=365)
    total = 0.0
    for timestamp, amount in items:
        try:
            if isinstance(timestamp, datetime):
                paid_on = timestamp.date()
            elif isinstance(timestamp, date):
                paid_on = timestamp
            elif hasattr(timestamp, "to_pydatetime"):
                paid_on = timestamp.to_pydatetime().date()
            else:
                paid_on = datetime.fromisoformat(str(timestamp)[:10]).date()
            value = float(amount)
        except (TypeError, ValueError, OverflowError):
            continue
        if start < paid_on <= end and math.isfinite(value) and value > 0:
            total += value
    return total


def _trailing_dividend_dps(ticker: str, as_of: date) -> float | None:
    try:
        dividends = yf.Ticker(ticker).dividends
    except Exception:
        return None
    return trailing_dividend_dps_from_series(dividends, as_of=as_of)


def trailing_dividend_dps(ticker: str, *, as_of: date | None = None) -> float | None:
    """Cached trailing cash dividends per share for current-yield calculations."""
    end = as_of or date.today()
    cache_key = f"yf:ttm-dividends:v1:{ticker.upper()}:{end.isoformat()}"
    hit = cache_get(cache_key)
    if hit is not None:
        return float(hit)
    value = _trailing_dividend_dps(ticker, end)
    if value is not None:
        cache_set(cache_key, value, ttl=TTL_PROFILE)
    return value


def _fast_info(ticker: str) -> dict[str, Any]:
    try:
        t = yf.Ticker(ticker)
        fi = t.fast_info
        out = {
            "last_price": getattr(fi, "last_price", None),
            "previous_close": getattr(fi, "previous_close", None),
            "market_cap": getattr(fi, "market_cap", None),
            "shares": getattr(fi, "shares", None),
            "currency": getattr(fi, "currency", None),
            "year_high": getattr(fi, "year_high", None),
            "year_low": getattr(fi, "year_low", None),
        }
        for k, v in list(out.items()):
            try:
                if v is None:
                    continue
                out[k] = float(v) if not isinstance(v, str) else v
            except Exception:
                out[k] = None
        return out
    except Exception:
        return {}


def fast_info(ticker: str) -> dict[str, Any]:
    return memoize(
        f"yf:fastinfo:{ticker.upper()}",
        lambda: _fast_info(ticker),
        ttl=TTL_PRICES,
    )


def _fiftytwo_week(ticker: str) -> tuple[float | None, float | None]:
    end = date.today()
    start = end - timedelta(days=400)
    try:
        t = yf.Ticker(ticker)
        df = t.history(start=start.isoformat(), end=end.isoformat(), interval="1d", auto_adjust=False)
        if df is None or df.empty:
            return None, None
        window = df.tail(252)  # ~52 trading weeks
        return float(window["Close"].min()), float(window["Close"].max())
    except Exception:
        return None, None


def fifty_two_week(ticker: str) -> tuple[float | None, float | None]:
    return memoize(
        f"yf:52w:{ticker.upper()}",
        lambda: _fiftytwo_week(ticker),
        ttl=TTL_PROFILE,
    )


def _sma_200(ticker: str) -> tuple[float | None, float | None]:
    """Simple 200-day moving average of adjusted closes and price/SMA ratio.

    Uses split/dividend-adjusted closes (``auto_adjust=True``). Returns
    ``(sma_200, price_to_sma200)`` where the latter is last close divided by
    the SMA (values below 1.0 mean trading under the 200 DMA).
    """
    n = 200
    end = date.today()
    start = end - timedelta(days=int(n * 1.75))
    try:
        t = yf.Ticker(ticker)
        df = t.history(
            start=start.isoformat(),
            end=end.isoformat(),
            interval="1d",
            auto_adjust=True,
        )
        if df is None or df.empty or len(df) < n:
            return None, None
        closes = df["Close"].astype(float)
        sma = float(closes.iloc[-n:].mean())
        last = float(closes.iloc[-1])
        if sma <= 0 or last <= 0:
            return None, None
        return sma, last / sma
    except Exception:
        return None, None


def sma_200(ticker: str) -> tuple[float | None, float | None]:
    return memoize(
        f"yf:sma200:v1:{ticker.upper()}",
        lambda: _sma_200(ticker),
        ttl=TTL_PRICES,
    )


def _price_return(ticker: str, years: int, *, auto_adjust: bool) -> float | None:
    """Total price return over the last `years` calendar years.

    Uses auto-adjusted closes (dividends/splits folded in) so that the
    result is apples-to-apples with long-run fundamental growth; a rising
    dividend stream shouldn't look like a falling price here.
    """
    if years <= 0:
        return None
    end = date.today()
    start = end - timedelta(days=int(years * 365.25) + 14)
    try:
        t = yf.Ticker(ticker)
        df = t.history(
            start=start.isoformat(),
            end=end.isoformat(),
            interval="1d",
            auto_adjust=auto_adjust,
        )
        if df is None or df.empty or len(df) < 2:
            return None
        first = float(df["Close"].iloc[0])
        last = float(df["Close"].iloc[-1])
        if first <= 0 or last <= 0:
            return None
        return (last / first) - 1.0
    except Exception:
        return None


def price_return(ticker: str, years: int = 5) -> float | None:
    return memoize(
        f"yf:priceret:{ticker.upper()}:{years}y",
        lambda: _price_return(ticker, years, auto_adjust=True),
        ttl=TTL_PROFILE,
    )


def share_price_return(ticker: str, years: int = 5) -> float | None:
    return memoize(
        f"yf:sharereturn:{ticker.upper()}:{years}y",
        lambda: _price_return(ticker, years, auto_adjust=False),
        ttl=TTL_PROFILE,
    )


def _company_info(ticker: str) -> dict[str, Any]:
    """Fetch soft-info fields that neither SEC nor Finnhub's free tier expose.

    We specifically pull CEO, employee count, share float, and business
    description from yfinance's Ticker.info. This is wrapped in try/except
    because Ticker.info is known to be flaky when Yahoo rotates its
    front-end (network errors, occasional 429s).
    """
    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
    except Exception:
        return {}

    ceo: str | None = None
    try:
        officers = info.get("companyOfficers") or []
        # Find the CEO (multiple officers listed); fall back to first.
        for off in officers:
            title = str(off.get("title") or "").lower()
            if "ceo" in title or "chief executive" in title:
                ceo = off.get("name") or None
                break
        if ceo is None and officers:
            ceo = officers[0].get("name") or None
    except Exception:
        ceo = None

    def _num(key: str) -> float | None:
        v = info.get(key)
        try:
            return float(v) if v is not None else None
        except Exception:
            return None

    # IPO date: yfinance exposes the first trade date as either a unix epoch
    # (`firstTradeDateEpochUtc`, seconds) or milliseconds
    # (`firstTradeDateMilliseconds`). Which one is populated varies by
    # ticker vintage; we try both.
    ipo_date: str | None = None
    try:
        from datetime import date as _d
        epoch_s = info.get("firstTradeDateEpochUtc")
        epoch_ms = info.get("firstTradeDateMilliseconds")
        if epoch_s:
            ipo_date = _d.fromtimestamp(int(epoch_s)).isoformat()
        elif epoch_ms:
            ipo_date = _d.fromtimestamp(int(epoch_ms) / 1000).isoformat()
    except Exception:
        ipo_date = None

    # Dividend calendar / forward yield (for tear sheet).
    ex_dividend_date: str | None = None
    try:
        from datetime import date as _d
        raw_ex = info.get("exDividendDate")
        if raw_ex is not None:
            if isinstance(raw_ex, (int, float)):
                ex_dividend_date = _d.fromtimestamp(int(raw_ex)).isoformat()
            elif isinstance(raw_ex, str) and len(raw_ex) >= 10:
                ex_dividend_date = raw_ex[:10]
    except Exception:
        ex_dividend_date = None

    # Derive forward yield instead of trusting Yahoo's unit-ambiguous field.
    dividend_rate = _num("dividendRate")
    current_price = _num("currentPrice") or _num("regularMarketPrice")
    dividend_yield_forward = (
        dividend_rate / current_price
        if dividend_rate is not None and current_price and current_price > 0
        else None
    )
    # Yahoo supplies this one in percentage points: 3.46 means 3.46%.
    avg_yield_points = _num("fiveYearAvgDividendYield")
    dividend_yield_5y_avg = (
        avg_yield_points / 100.0 if avg_yield_points is not None else None
    )

    return {
        "ceo": ceo,
        "employees": _num("fullTimeEmployees"),
        "float_shares": _num("floatShares"),
        "long_description": info.get("longBusinessSummary") or None,
        "website": info.get("website") or None,
        "ipo_date": ipo_date,
        "sector": info.get("sector") or None,
        "industry_yf": info.get("industry") or None,
        "held_percent_insiders": _num("heldPercentInsiders"),
        "held_percent_institutions": _num("heldPercentInstitutions"),
        "ex_dividend_date": ex_dividend_date,
        "dividend_yield_forward": dividend_yield_forward,
        "dividend_yield_5y_avg": dividend_yield_5y_avg,
    }


def company_info(ticker: str) -> dict[str, Any]:
    """Cache soft company info, but never cache an empty result.

    The generic memoizer treats ``{}`` as a hit (``{} is not None``), which
    would lock in a rate-limited/failed Yahoo fetch for the full TTL — leaving
    the Company Brief permanently missing website + description until expiry.
    Skip caching empties so the next load retries once Yahoo recovers.
    """
    cache_key = f"yf:info:v2:{ticker.upper()}"
    hit = cache_get(cache_key)
    if hit:
        return hit
    value = _company_info(ticker)
    if value:
        cache_set(cache_key, value, ttl=TTL_PROFILE)
    return value
