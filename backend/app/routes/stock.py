"""Equity sheet API.

GET /api/stock/{ticker}        - Full normalized equity sheet
GET /api/stock/{ticker}/prices - Historical price series for charts
GET /api/stock/{ticker}/valuation - Football field + data-quality checks only
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from ..analysis.data_quality import data_quality_report
from ..analysis.football_field import valuation_view
from ..analysis.quality import quality_view
from ..metrics.ratios import annual_fiscal_period_ends, compute_all
from ..repository import (
    get_cached_tearsheet_with_age,
    upsert_tearsheet,
)
from ..sources import finnhub, sec, sec_facts, sec_statements
from ..sources import yf as yfin
from ..sources.intl_universe_bundles import intl_listing_display_name
from ..sources.krx_universe import korea_krx_name_for_symbol
from ..sources.yf_international import build_intl_stock_payload, yf_intl_region

router = APIRouter(prefix="/api/stock", tags=["stock"])
log = logging.getLogger("valueline.stock")

# How long a cached equity sheet is considered fresh before we recompute it.
# SEC facts are effectively static once filed; the freshness window mainly
# governs how often we refresh the live quote embedded in the payload.
TEARSHEET_MAX_AGE_SEC = 6 * 3600
# Current normalized statement payload schema.
STATEMENT_SCHEMA_VERSION = 12


# Tickers with an in-flight background refresh (dedup guard for SWR).
_REFRESHING: set[str] = set()


async def _build_and_store(ticker: str, *, fast: bool = False) -> dict[str, Any]:
    """Build + cache a sheet. ``fast`` skips the ~5s as-filed statements fetch
    and completes it in the background, so first views return quickly."""
    payload = await _build_stock_payload(ticker, include_as_filed=not fast)
    market = yf_intl_region(ticker)
    if not market:
        if payload.get("data_source") == "yfinance_intl":
            market = (payload.get("company") or {}).get("intl_region") or "otc"
        else:
            market = "sec"
    await upsert_tearsheet(ticker, payload, market=market)
    if fast and payload.get("data_source") == "sec_edgar":
        asyncio.create_task(_complete_as_filed(ticker, dict(payload), market))
    return payload


async def _complete_as_filed(ticker: str, payload: dict[str, Any], market: str) -> None:
    """Fetch the slow as-filed statements after a fast build and re-cache."""
    cik = (payload.get("company") or {}).get("cik")
    if not cik:
        return
    try:
        as_filed = await sec_statements.fetch_filing_statements(cik, form="10-K")
    except Exception:
        log.warning("as-filed statements fetch failed for %s", ticker, exc_info=True)
        return
    payload["as_filed"] = sec_statements.backfill_balance_history(
        as_filed,
        payload.get("metrics", {}).get("annual", []),
        years=5,
    )
    await upsert_tearsheet(ticker, payload, market=market)


async def _refresh_in_background(ticker: str) -> None:
    if ticker in _REFRESHING:
        return
    _REFRESHING.add(ticker)
    try:
        await _build_and_store(ticker)
    except Exception:
        log.exception("background refresh failed for %s", ticker)
    finally:
        _REFRESHING.discard(ticker)


@router.get("/{ticker}")
async def get_stock(
    ticker: str, refresh: bool = Query(False)
) -> dict[str, Any]:
    """Serve an equity sheet from the DB cache, stale-while-revalidate.

    Any cached sheet (current schema) returns instantly; if it is older than
    TEARSHEET_MAX_AGE_SEC, a background task rebuilds it so the next view is
    fresh. Only never-cached tickers pay the full live build.
    """
    return _with_analysis(await _load_sheet(ticker, refresh=refresh))


async def _load_sheet(ticker: str, *, refresh: bool = False) -> dict[str, Any]:
    ticker = ticker.upper().strip()
    if not refresh:
        cached, age = await get_cached_tearsheet_with_age(ticker)
        if cached is not None:
            schema_version = cached.get("statement_schema_version")
            # Yahoo-built (non-SEC) sheets carry no schema version.
            if schema_version == STATEMENT_SCHEMA_VERSION or cached.get("data_source") == "yfinance_intl":
                if age is not None and age > TEARSHEET_MAX_AGE_SEC:
                    asyncio.create_task(_refresh_in_background(ticker))
                return cached

    # First-ever build: include the as-filed statements synchronously so they're
    # always present on first view (no "appears only after refresh"). The SEC
    # R-files are disk-cached (6h) and pre-warmed by the ingest, so this is a
    # one-time cost per ticker.
    return await _build_and_store(ticker, fast=False)


def _with_analysis(payload: dict[str, Any]) -> dict[str, Any]:
    """Attach serve-time analysis (never persisted, so it also applies to
    sheets cached before these checks existed): data-quality checks and the
    valuation football field, which is suppressed when a check fails."""
    out = dict(payload)
    try:
        dq = data_quality_report(payload)
        out["data_quality"] = dq
        out["valuation"] = {"football_field": valuation_view(payload, dq)}
    except Exception:  # analysis must never take the sheet down
        log.exception("analysis failed for %s", (payload.get("company") or {}).get("ticker"))
        out.setdefault("data_quality", None)
    return out


@router.get("/{ticker}/valuation")
async def get_valuation(ticker: str) -> dict[str, Any]:
    """Just the football field and data-quality report for a ticker."""
    sheet = _with_analysis(await _load_sheet(ticker))
    return {
        "ticker": ticker.upper().strip(),
        "price": (sheet.get("quote") or {}).get("price"),
        "data_quality": sheet.get("data_quality"),
        "football_field": (sheet.get("valuation") or {}).get("football_field"),
    }


async def _build_stock_payload(
    ticker: str, *, include_as_filed: bool = True
) -> dict[str, Any]:
    ticker = ticker.upper().strip()
    resolved = await sec.resolve_ticker(ticker)
    intl_region = yf_intl_region(ticker)
    # Suffix-less symbols with no SEC filings (US OTC and friends) fall back to
    # the Yahoo-only pipeline instead of 404ing.
    if not resolved and not intl_region:
        intl_region = "otc"

    if not resolved and intl_region:
        payload = await asyncio.to_thread(build_intl_stock_payload, ticker, intl_region)
        if not payload:
            raise HTTPException(
                status_code=404,
                detail=f"Ticker '{ticker}' — no Yahoo Finance data (international yfinance path)",
            )
        if intl_region == "kr":
            nk = korea_krx_name_for_symbol(ticker)
            if nk:
                co = payload.setdefault("company", {})
                co["name_kr"] = nk
                co["name"] = nk
        elif intl_region in ("jp", "ca", "eu"):
            nl = intl_listing_display_name(intl_region, ticker)
            if nl:
                co = payload.setdefault("company", {})
                co["name_listing"] = nl
                co["name"] = nl
        return payload

    if not resolved:
        raise HTTPException(status_code=404, detail=f"Ticker '{ticker}' not found in SEC EDGAR registry")

    cik = resolved["cik_str"]

    # Fetch in parallel where possible.
    nf_task = asyncio.create_task(sec_facts.normalized_facts_for(ticker, cik))
    sub_task = asyncio.create_task(sec.submissions(cik))
    quote_task = asyncio.create_task(finnhub.quote(ticker))
    profile_task = asyncio.create_task(finnhub.profile(ticker))
    peers_task = asyncio.create_task(finnhub.peers(ticker))
    # "Statements as filed" view (rendered HTML from the filing archive).
    # By far the slowest fetch (~5s) — skipped when ``include_as_filed`` is
    # False so first views return fast; a background task fills it in.
    as_filed_task = (
        asyncio.create_task(sec_statements.fetch_filing_statements(cik, form="10-K"))
        if include_as_filed
        else None
    )

    nf = await nf_task
    submissions = await sub_task
    quote = await quote_task
    profile = await profile_task
    peers = await peers_task
    as_filed = None
    if as_filed_task is not None:
        try:
            as_filed = await as_filed_task
        except Exception:
            as_filed = None

    fy_ends = annual_fiscal_period_ends(nf)
    fy_prices = await finnhub.adj_close_on_or_before(ticker, fy_ends)
    if not fy_prices:
        fy_prices = yfin.adj_close_on_or_before(ticker, fy_ends)
    fy_div_dps = yfin.dividend_dps_per_fy_window(ticker, fy_ends)
    ttm_div_dps = yfin.trailing_dividend_dps(ticker)

    # Price: prefer Finnhub ("c"), fall back to yfinance last price.
    price: float | None = None
    if quote and quote.get("c"):
        price = float(quote["c"])
    fi: dict[str, Any] = {}
    if price is None:
        fi = yfin.fast_info(ticker) or {}
        if fi.get("last_price"):
            price = float(fi["last_price"])

    if not fi:
        fi = yfin.fast_info(ticker) or {}
    traded_market_cap = fi.get("market_cap")

    # Keep the traded listing's share basis for ADRs. Foreign filings commonly
    # report ordinary shares, which cannot be multiplied directly by the ADR price.
    shares_out: float | None = None
    if traded_market_cap and price:
        shares_out = float(traded_market_cap) / float(price)
    if shares_out is None:
        pit = nf.point_in_time.get("shares_outstanding") or []
        if pit:
            shares_out = pit[-1].value
    if shares_out is None:
        if fi.get("shares"):
            shares_out = float(fi["shares"])
    if shares_out is None and profile and profile.get("shareOutstanding"):
        shares_out = float(profile["shareOutstanding"]) * 1_000_000

    low, high = await finnhub.fifty_two_week(ticker)
    if low is None or high is None:
        y_lo, y_hi = yfin.fifty_two_week(ticker)
        low = low if low is not None else y_lo
        high = high if high is not None else y_hi

    metrics = compute_all(
        nf,
        price=price,
        shares_outstanding=shares_out,
        market_cap_override=traded_market_cap,
        fifty_two_week=(low, high),
        fy_end_adj_close=fy_prices or None,
        fy_dividend_dps=fy_div_dps or None,
        ttm_dividend_dps=ttm_div_dps,
    )
    as_filed = sec_statements.backfill_balance_history(
        as_filed,
        metrics.get("annual", []),
        years=5,
    )
    quality = quality_view(nf, years=10, fy_end_adj_close=fy_prices or None)

    # Submissions -> company metadata (SEC is the base, Finnhub adds logo/
    # industry, yfinance adds officers/employees/float which neither expose).
    addresses = submissions.get("addresses", {}) if submissions else {}
    yinfo = yfin.company_info(ticker) or {}
    # Float %: yfinance gives shares in float; divide by total shares to get %.
    float_pct: float | None = None
    if yinfo.get("float_shares") and shares_out:
        try:
            float_pct = float(yinfo["float_shares"]) / float(shares_out)
        except Exception:
            float_pct = None

    fin_ind = (profile or {}).get("finnhubIndustry") if profile else None
    industry_label = fin_ind or yinfo.get("industry_yf") or submissions.get("sicDescription")

    insiders_pct = yinfo.get("held_percent_insiders")
    institutions_pct = yinfo.get("held_percent_institutions")
    institutions_float_pct = None
    if float_pct and institutions_pct is not None:
        try:
            fp = float(float_pct)
            if fp > 0:
                institutions_float_pct = float(institutions_pct) / fp
        except Exception:
            institutions_float_pct = None

    company = {
        "ticker": ticker,
        "cik": cik,
        "name": resolved["name"],
        "exchange": submissions.get("exchanges", [None])[0] if submissions.get("exchanges") else None,
        "sic": submissions.get("sic"),
        "sic_description": submissions.get("sicDescription"),
        "category": submissions.get("category"),
        "fiscal_year_end": submissions.get("fiscalYearEnd"),
        "website": (profile or {}).get("weburl") or yinfo.get("website") or submissions.get("website"),
        "ipo_date": (profile or {}).get("ipo") or yinfo.get("ipo_date"),
        "country": (profile or {}).get("country") or submissions.get("stateOfIncorporationDescription"),
        # Monetary unit of the XBRL facts vs. the currency the price is quoted in.
        # A 20-F filer (e.g. TSM: TWD statements, USD ADR price) mismatches.
        "reporting_currency": getattr(nf, "reporting_currency", None),
        "quote_currency": fi.get("currency") or "USD",
        "logo": (profile or {}).get("logo"),
        "sector": yinfo.get("sector"),
        "industry": industry_label,
        "description": (
            yinfo.get("long_description")
            or submissions.get("description")
            or (profile or {}).get("description")
        ),
        "address": addresses.get("business"),
        "phone": submissions.get("phone"),
        # yfinance-sourced soft info
        "ceo": yinfo.get("ceo"),
        "employees": yinfo.get("employees"),
        "float_shares": yinfo.get("float_shares"),
        "float_pct": float_pct,
        "insiders_pct": insiders_pct,
        "institutions_pct": institutions_pct,
        "institutions_float_pct": institutions_float_pct,
        # Reserved for future Finnhub / filings enrichment (13F counts, etc.).
        "institution_holders": None,
        "insider_net_buy_6m": None,
        "ex_dividend_date": yinfo.get("ex_dividend_date"),
        "dividend_yield_forward": yinfo.get("dividend_yield_forward"),
        "dividend_yield_5y_avg": yinfo.get("dividend_yield_5y_avg"),
        "pe_median_4y": None,
    }

    quote_out = {
        "price": price,
        "change": (quote or {}).get("d"),
        "change_percent": (quote or {}).get("dp"),
        "previous_close": (quote or {}).get("pc"),
        "day_high": (quote or {}).get("h"),
        "day_low": (quote or {}).get("l"),
        "day_open": (quote or {}).get("o"),
        "timestamp": (quote or {}).get("t"),
        "fifty_two_week_low": low,
        "fifty_two_week_high": high,
    }

    return {
        "company": company,
        "quote": quote_out,
        "metrics": metrics,
        "quality": quality,
        "valuation": {},
        "peers": peers or [],
        "as_filed": as_filed,
        "updated_at": date.today().isoformat(),
        "data_source": "sec_edgar",
        "data_source_detail": "Fundamentals from SEC EDGAR XBRL; market data Finnhub / Yahoo",
        "statement_schema_version": STATEMENT_SCHEMA_VERSION,
    }


@router.get("/{ticker}/as-filed")
async def get_as_filed(
    ticker: str,
    form: str = Query("10-K", pattern="^(10-K|10-Q|20-F|40-F)$"),
) -> dict[str, Any]:
    """Return the SEC-rendered primary financial statements from the most
    recent filing of the given form.  This uses the filing's R*.htm files,
    which SEC generates from the filing's own presentation linkbase - so
    what you get back is precisely the structure the company reported,
    with their own line-item labels and XBRL tags."""
    ticker = ticker.upper().strip()
    resolved = await sec.resolve_ticker(ticker)
    if not resolved:
        raise HTTPException(status_code=404, detail=f"Ticker '{ticker}' not found")
    out = await sec_statements.fetch_filing_statements(resolved["cik_str"], form=form)
    if not out:
        raise HTTPException(status_code=404, detail=f"No {form} statements found")
    return out


@router.get("/{ticker}/prices")
async def get_prices(
    ticker: str,
    period: str = Query("5y", pattern="^(1mo|3mo|6mo|ytd|1y|5y|10y|max)$"),
) -> dict[str, Any]:
    # yfinance accepts: "1mo","3mo","6mo","ytd","1y","5y","10y","max"
    # We just pass through.
    sym = ticker.upper()
    if yf_intl_region(sym):
        rows = yfin.price_history(sym, period=period)
    else:
        # Finnhub free tier blocks candles (403), so yfinance is the price-chart
        # source for US tickers.
        rows = await finnhub.price_history(sym, period=period)
        if not rows:
            rows = yfin.price_history(sym, period=period)
    return {"ticker": sym, "period": period, "series": rows}


@router.get("/{ticker}/news")
async def get_news(ticker: str, days: int = 30) -> dict[str, Any]:
    to_d = date.today()
    from_d = to_d - timedelta(days=days)
    items = await finnhub.news(ticker, from_d.isoformat(), to_d.isoformat())
    return {"ticker": ticker.upper(), "items": items[:25]}
