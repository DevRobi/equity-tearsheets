"""Strategy-driven screener.

Each call resolves to one of the registered :mod:`app.strategies` (or, if no
strategy is given, the free-form filter set from query params).

Endpoints:
  GET /api/screener/strategies        - list registered strategies + their default filters
  GET /api/screener/stream             - same params as batch screener; NDJSON stream of passes as rows finish
  GET /api/screener?strategy=li_lu_compounder
  GET /api/screener?country=kr         - Korea: full KRX list → Yahoo symbols (cached) + manual files
  GET /api/screener?min_roic=0.15&max_p_fcf=25  (free-form; no named strategy)

Query-param overrides (e.g. min_roic=0.20) always override the strategy's
defaults for the matching field, so the UI can show strategy defaults as
starting values and let users tweak in place.

Market ``country`` (default ``sec``): SEC registry only, or ``kr`` / ``jp`` /
``ca`` / ``eu``. Korea merges **FinanceDataReader/KRX** listings into ``*.KS`` /
``*.KQ`` (cached); Japan uses **TSE** via FinanceDataReader; Canada uses TSX +
TSX-V JSON; Europe merges STOXX 600 + Wikipedia index tables (cached). All merge
``universe_intl.txt`` plus optional ``universe_<region>.txt``.
"""
from __future__ import annotations

import asyncio
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from ..cache import amemoize
from ..metrics.ratios import compute_all
from ..repository import (
    bulk_upsert_fundamentals_rows,
    get_fundamentals_rows,
)
from ..sources import financialdata, finnhub, sec, sec_edgar_facts, sec_facts
from ..sources import yf as yfin
from ..sources.intl_universe_bundles import (
    canada_yahoo_symbols,
    europe_yahoo_symbols,
    intl_listing_display_name,
    japan_yahoo_symbols,
)
from ..sources.krx_universe import korea_krx_name_for_symbol, korea_yahoo_symbols
from ..sources.yf_international import intl_screener_row, yf_intl_region
from ..strategies import all_strategies, get as get_strategy
from ..strategies.base import Filter, Strategy

router = APIRouter(prefix="/api/screener", tags=["screener"])


def _screener_log(message: str) -> None:
    ts = datetime.now().isoformat(timespec="seconds")
    print(f"[screener {ts}] {message}", flush=True)


def _looks_like_yahoo_refusal(message: str | None) -> bool:
    if not message:
        return False
    text = message.lower()
    needles = (
        "rate limit",
        "ratelimit",
        "too many requests",
        "429",
        "unauthorized",
        "forbidden",
        "crumb",
        "connection refused",
        "connection reset",
        "remote end closed",
    )
    return any(needle in text for needle in needles)


def _sanitize_json(obj: Any) -> Any:
    """Starlette :class:`JSONResponse` uses ``json.dumps(..., allow_nan=False)``, which
    raises on NaN / ±inf — and rejects numpy non-finite payloads. Map those to JSON
    ``null`` so screened rows cannot abort the response."""
    try:
        if type(obj).__module__.startswith("numpy") and hasattr(obj, "item"):
            return _sanitize_json(obj.item())
    except Exception:
        pass
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    return obj


UNIVERSE_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "universe.txt"
SPINOFFS_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "spinoffs.txt"
HF_IDEAS_Q4_2025_PATH = (
    Path(__file__).resolve().parent.parent.parent / "data" / "hedge_fund_ideas_q4_2025.txt"
)


def _load_spinoff_curated_set() -> frozenset[str]:
    """Tickers listed in data/spinoffs.txt (curated spinoff watchlist)."""
    if not SPINOFFS_PATH.exists():
        return frozenset()
    out: set[str] = set()
    for line in SPINOFFS_PATH.read_text().splitlines():
        t = line.strip().upper()
        if t and not t.startswith("#"):
            out.add(t)
    return frozenset(out)


SPINOFF_CURATED_TICKERS = _load_spinoff_curated_set()


def _load_hf_ideas_q4_2025_set() -> frozenset[str]:
    if not HF_IDEAS_Q4_2025_PATH.exists():
        return frozenset()
    out: set[str] = set()
    for line in HF_IDEAS_Q4_2025_PATH.read_text().splitlines():
        t = line.strip().upper()
        if t and not t.startswith("#"):
            out.add(t)
    return frozenset(out)


HF_IDEAS_Q4_2025_TICKERS = _load_hf_ideas_q4_2025_set()


_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
INTL_UNIVERSE_PATH = _DATA_DIR / "universe_intl.txt"

_ALLOWED_SCREENER_MARKETS = frozenset(
    {"sec", "kr", "jp", "ca", "eu", "hk", "sg", "in", "br", "mx", "id", "my", "otc"}
)


def _normalize_screener_country(country: str) -> str:
    c = (country or "sec").strip().lower()
    if c not in _ALLOWED_SCREENER_MARKETS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown market '{country}'. Use sec, kr, jp, ca, or eu.",
        )
    return c


def _parse_markets(country: str) -> list[str]:
    """Parse a comma-separated ``country`` param into an ordered, de-duped market list."""
    out: list[str] = []
    for part in (country or "sec").split(","):
        part = part.strip()
        if not part:
            continue
        m = _normalize_screener_country(part)
        if m not in out:
            out.append(m)
    return out or ["sec"]


def _overlay_curated_flags(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Re-apply curated list flags at read time so DB rows track the txt files."""
    for r in rows:
        t = str(r.get("ticker") or "").upper()
        r["spinoff_curated"] = 1.0 if t in SPINOFF_CURATED_TICKERS else None
        r["hf_ideas_q4_2025"] = 1.0 if t in HF_IDEAS_Q4_2025_TICKERS else None
    return rows


async def _db_rows_for_market(market: str) -> list[dict[str, Any]]:
    """Cached fundamentals rows for a market; empty list when not ingested yet."""
    try:
        rows = await get_fundamentals_rows(market)
    except Exception:
        return []
    for row in rows:
        # Older rows divided the latest fiscal-year DPS by today's price. That
        # is neither a trailing nor forward yield, so hide it until refreshed.
        if row.get("dividend_yield_basis") != "ttm_cash_365d":
            row["dividend_yield"] = None
    return _overlay_curated_flags(rows)


def _load_intl_universe_extra() -> list[str]:
    if not INTL_UNIVERSE_PATH.exists():
        return []
    out: list[str] = []
    for line in INTL_UNIVERSE_PATH.read_text().splitlines():
        t = line.strip().upper()
        if t and not t.startswith("#"):
            out.append(t)
    return out


def _load_region_universe_supplement(region: str) -> list[str]:
    """Optional ``universe_<region>.txt`` (e.g. universe_kr.txt) merged into regional scans."""
    path = _DATA_DIR / f"universe_{region.lower()}.txt"
    if not path.exists():
        return []
    out: list[str] = []
    for line in path.read_text().splitlines():
        t = line.strip().upper()
        if t and not t.startswith("#"):
            out.append(t)
    return out


async def _read_sec_only_universe() -> list[str]:
    """Tickers with SEC EDGAR filings only (no Yahoo-intl merge)."""
    if not UNIVERSE_PATH.exists():
        return []
    tickers: list[str] = []
    for line in UNIVERSE_PATH.read_text().splitlines():
        t = line.strip().upper()
        if t == "__ALL_SEC__":
            # Full SEC registry via EdgarTools (carries the listing exchange too).
            universe, _exch = await asyncio.to_thread(sec_edgar_facts.sec_universe)
            return universe
        if t and not t.startswith("#"):
            tickers.append(t)
    if not tickers:
        return []
    tm = await sec.ticker_map()
    return sorted({x for x in tickers if x in tm})


def _manual_intl_tickers_for_region(region: str) -> list[str]:
    """Symbols from ``universe_intl.txt`` + optional ``universe_<region>.txt`` for that Yahoo bucket.

    The ``otc`` market is Yahoo-backed but suffix-less (plain US OTC symbols),
    so it accepts tickers that map to no suffix region — from universe_otc.txt only.
    """
    r = region.lower()
    if r == "otc":
        out = [t for t in _load_region_universe_supplement(r) if yf_intl_region(t) is None]
        return sorted(set(out))
    merged = list(_load_intl_universe_extra())
    merged.extend(_load_region_universe_supplement(r))
    out = [t for t in merged if yf_intl_region(t) == r]
    return sorted(set(out))


async def _financialdata_symbols_for_region(region: str) -> list[str]:
    """Directory symbols (financialdata.net) for a Yahoo market. Best-effort: []
    if the source is unconfigured/unavailable, so existing sources still stand."""
    r = region.lower()
    try:
        if r == "otc":
            return [t for t in await financialdata.otc_symbols() if yf_intl_region(t) is None]
        return [t for t in await financialdata.international_symbols() if yf_intl_region(t) == r]
    except Exception:
        return []


async def universe_for_screener(country: str, tickers_param: str | None) -> list[str]:
    """Resolve scan list: optional explicit ``tickers`` override, else SEC-only or regional Yahoo list."""
    c = _normalize_screener_country(country)
    if tickers_param:
        raw = [t.strip().upper() for t in tickers_param.split(",") if t.strip()]
        if not raw:
            return []
        if c == "sec":
            tm = await sec.ticker_map()
            return sorted([t for t in raw if t in tm])
        if c == "otc":
            return sorted([t for t in raw if yf_intl_region(t) is None])
        return sorted([t for t in raw if yf_intl_region(t) == c])
    if c == "sec":
        return await _read_sec_only_universe()
    if c == "kr":
        manual_kr = _manual_intl_tickers_for_region("kr")
        krx_syms = await korea_yahoo_symbols()
        directory = await _financialdata_symbols_for_region("kr")
        return sorted(set(manual_kr) | set(krx_syms) | set(directory))
    if c == "jp":
        manual = _manual_intl_tickers_for_region("jp")
        auto = await japan_yahoo_symbols()
        directory = await _financialdata_symbols_for_region("jp")
        return sorted(set(manual) | set(auto) | set(directory))
    if c == "ca":
        manual = _manual_intl_tickers_for_region("ca")
        auto = await canada_yahoo_symbols()
        directory = await _financialdata_symbols_for_region("ca")
        return sorted(set(manual) | set(auto) | set(directory))
    if c == "eu":
        manual = _manual_intl_tickers_for_region("eu")
        auto = await europe_yahoo_symbols()
        directory = await _financialdata_symbols_for_region("eu")
        return sorted(set(manual) | set(auto) | set(directory))
    # Single-exchange Yahoo markets with no bespoke auto-discovery (otc, hk, sg,
    # in, br, mx, id, my): universe = manual file + financialdata.net directory.
    manual = _manual_intl_tickers_for_region(c)
    directory = await _financialdata_symbols_for_region(c)
    return sorted(set(manual) | set(directory))


async def _row_for(ticker: str) -> dict[str, Any] | None:
    async def _compute() -> dict[str, Any] | None:
        resolved = await sec.resolve_ticker(ticker)
        if resolved:
            cik = resolved["cik_str"]
            nf = await sec_facts.normalized_facts_for(ticker, cik)

            q = await finnhub.quote(ticker)
            price = (q or {}).get("c")
            fi = yfin.fast_info(ticker)
            if not price:
                price = fi.get("last_price")

            traded_market_cap = fi.get("market_cap")
            shares = None
            if traded_market_cap and price:
                shares = float(traded_market_cap) / float(price)
            elif fi.get("shares"):
                shares = fi.get("shares")
            if not shares:
                p = await finnhub.profile(ticker)
                if p and p.get("shareOutstanding"):
                    shares = float(p["shareOutstanding"]) * 1_000_000

            low_52, high_52 = yfin.fifty_two_week(ticker)
            ttm_div_dps = yfin.trailing_dividend_dps(ticker)
            m = compute_all(
                nf,
                price=price,
                shares_outstanding=shares,
                market_cap_override=traded_market_cap,
                fifty_two_week=(low_52, high_52),
                ttm_dividend_dps=ttm_div_dps,
            )
            # 5-year share-price return, used by the Pabrai screen to find
            # falling prices against improving free cash flow.
            price_ret_5y = yfin.share_price_return(ticker, years=5)
            ft = m.get("fifty_two_week") or {}
            wk_low = ft.get("low")
            wk_high = ft.get("high")
            pct_above_52w_low: float | None = None
            if price is not None and wk_low is not None and wk_low > 0:
                pct_above_52w_low = (price - wk_low) / wk_low
            range_position_52w: float | None = None
            if (
                price is not None
                and wk_low is not None
                and wk_high is not None
                and wk_high > wk_low
            ):
                range_position_52w = (price - wk_low) / (wk_high - wk_low)
            sma200, price_to_sma200 = yfin.sma_200(ticker)
            row: dict[str, Any] = {
                "ticker": ticker,
                "name": resolved["name"],
                "exchange": sec_edgar_facts.exchange_for(ticker),
                "price": price,
                "market_cap": m["valuation"]["market_cap"],
                "pe_ttm": m["valuation"]["pe_ttm"],
                "p_book": m["valuation"]["p_book"],
                "peg": m["valuation"]["peg"],
                "p_fcf": m["valuation"]["p_fcf"],
                "ev_ebitda": m["valuation"]["ev_ebitda"],
                "ev_ebit": m["valuation"]["ev_ebit"],
                "fcf_yield": m["valuation"]["fcf_yield"],
                "earnings_yield": m["valuation"]["earnings_yield"],
                "gross_margin": m["margins"]["gross"],
                "fcf_margin": m["margins"]["fcf"],
                "ebit_margin": m["margins"]["ebit"],
                "net_margin": m["margins"]["net"],
                "roic": m["returns"]["roic"],
                "roe": m["returns"]["roe"],
                "roa": m["returns"]["roa"],
                "revenue_3y": m["growth"]["revenue_3y"],
                "revenue_5y": m["growth"].get("revenue_5y"),
                "eps_3y": m["growth"]["eps_3y"],
                "eps_5y": m["growth"].get("eps_5y"),
                "fcf_3y": m["growth"]["fcf_3y"],
                "fcf_5y": m["growth"].get("fcf_5y"),
                "fcf_positive_yoy_years": m["growth"].get("fcf_positive_yoy_years"),
                "fcf_to_ni": m["quality"]["fcf_to_ni"],
                "net_cash": m["valuation"]["net_cash"],
                "current_assets": m["balance_sheet"]["current_assets"],
                "total_liabilities": m["balance_sheet"]["total_liabilities"],
                "net_current_asset_value": m["balance_sheet"]["net_current_asset_value"],
                "ncav_to_market_cap": m["balance_sheet"]["ncav_to_market_cap"],
                "price_return_5y": price_ret_5y,
                "fifty_two_week_low": wk_low,
                "fifty_two_week_high": wk_high,
                "pct_above_52w_low": pct_above_52w_low,
                "range_position_52w": range_position_52w,
                "sma_200": sma200,
                "price_to_sma200": price_to_sma200,
                "spinoff_curated": 1.0 if ticker in SPINOFF_CURATED_TICKERS else None,
                "hf_ideas_q4_2025": 1.0 if ticker in HF_IDEAS_Q4_2025_TICKERS else None,
                "data_source": "sec_edgar",
            }
            row.update(_derivable_row_fields(m, price))
            return row

        region = yf_intl_region(ticker)
        if not region:
            return None

        def _intl_row_sync() -> dict[str, Any] | None:
            row = intl_screener_row(ticker, region)
            if row is None:
                return None
            if region == "kr":
                nk = korea_krx_name_for_symbol(ticker)
                if nk:
                    row["name_kr"] = nk
                    row["name"] = nk
            elif region in ("jp", "ca", "eu"):
                nl = intl_listing_display_name(region, ticker)
                if nl:
                    row["name_listing"] = nl
                    row["name"] = nl
            row["spinoff_curated"] = 1.0 if ticker in SPINOFF_CURATED_TICKERS else None
            row["hf_ideas_q4_2025"] = 1.0 if ticker in HF_IDEAS_Q4_2025_TICKERS else None
            return row

        return await asyncio.to_thread(_intl_row_sync)

    return await amemoize(f"screener:row:v19:{ticker}", _compute, ttl=3600)


@router.get("/strategies")
def list_strategies() -> dict[str, Any]:
    return _sanitize_json({"strategies": [s.to_dict() for s in all_strategies()]})


async def _gather_rows(universe: list[str], *, market: str = "sec") -> list[dict[str, Any]]:
    if market != "sec":
        out: list[dict[str, Any]] = []
        for idx, t in enumerate(universe):
            row, _attempts, _err = await _fetch_intl_row_with_retry(t, market_hint=market)
            if row:
                out.append(row)
            if idx < len(universe) - 1:
                await asyncio.sleep(_INTL_FIXED_DELAY_SEC)
        return out

    sem = asyncio.Semaphore(5)

    async def _one(t: str) -> dict[str, Any] | None:
        async with sem:
            try:
                return await _row_for(t)
            except Exception:
                return None

    raw = await asyncio.gather(*[_one(t) for t in universe])
    return [r for r in raw if r]


# --- CAGR over a user-selected window (1–10 fiscal years) ------------------
# The screener row carries pre-computed CAGRs for every window so a year picker
# in the UI can filter against revenue/eps/fcf/ebitda growth over N years. The
# computation is shared with the Yahoo path so the filter works on every market.
from ..metrics.cagr import (
    CAGR_MAX_YEARS as _CAGR_MAX_YEARS,
    CAGR_METRICS as _CAGR_METRICS,
    SHARE_BUYBACK_MAX_YEARS as _SHARE_BUYBACK_MAX_YEARS,
    derivable_row_fields as _derivable_row_fields,
)


def _windowed_filters_from_params(values: dict[str, Any]) -> list[Filter]:
    """Build filters for CAGR and cumulative share-buyback windows."""
    out: list[Filter] = []
    for metric in _CAGR_METRICS:
        years = values.get(f"{metric}_cagr_years")
        years = int(years) if years else 3
        years = max(1, min(_CAGR_MAX_YEARS, years))
        field = f"{metric}_cagr_{years}"
        lo = values.get(f"min_{metric}_cagr")
        hi = values.get(f"max_{metric}_cagr")
        if lo is not None:
            out.append(Filter(field, ">=", lo, f"{field} >= {lo}"))
        if hi is not None:
            out.append(Filter(field, "<=", hi, f"{field} <= {hi}"))
    years = values.get("share_buyback_years")
    years = int(years) if years else 1
    years = max(1, min(_SHARE_BUYBACK_MAX_YEARS, years))
    field = f"share_buyback_{years}"
    lo = values.get("min_share_buyback")
    hi = values.get("max_share_buyback")
    if lo is not None:
        out.append(Filter(field, ">=", lo, f"{field} >= {lo}"))
    if hi is not None:
        out.append(Filter(field, "<=", hi, f"{field} <= {hi}"))
    return out


def _passes_custom_filter(filt: Filter, row: dict[str, Any]) -> bool:
    value = row.get(filt.field)
    # StockAnalysis-style "P/FCF under" screens retain companies where P/FCF
    # is unavailable (typically financials or negative FCF). A negative
    # multiple is normalized to None by compute_all and follows the same rule.
    if filt.field == "p_fcf" and filt.cmp in {"<", "<="} and value is None:
        return True
    return filt.passes(value)


# Free-form param fields that can override any strategy's default thresholds
# or, if no strategy is selected, apply as the filter set directly.
_OVERRIDE_FIELDS: dict[str, tuple[str, str]] = {
    # param name -> (row field, comparator). Every metric supports both a min and a max.
    "min_roic": ("roic", ">="),
    "max_roic": ("roic", "<="),
    "min_ebit_margin": ("ebit_margin", ">="),
    "max_ebit_margin": ("ebit_margin", "<="),
    "min_roe": ("roe", ">="),
    "max_roe": ("roe", "<="),
    "min_fcf_margin": ("fcf_margin", ">="),
    "max_fcf_margin": ("fcf_margin", "<="),
    "min_gross_margin": ("gross_margin", ">="),
    "max_gross_margin": ("gross_margin", "<="),
    "min_revenue_3y": ("revenue_3y", ">="),
    "max_revenue_3y": ("revenue_3y", "<="),
    "min_eps_3y": ("eps_3y", ">="),
    "max_eps_3y": ("eps_3y", "<="),
    "min_fcf_3y": ("fcf_3y", ">="),
    "max_fcf_3y": ("fcf_3y", "<="),
    "min_fcf_5y": ("fcf_5y", ">="),
    "max_fcf_5y": ("fcf_5y", "<="),
    "min_fcf_positive_yoy_years": ("fcf_positive_yoy_years", ">="),
    "max_fcf_positive_yoy_years": ("fcf_positive_yoy_years", "<="),
    "min_fcf_to_ni": ("fcf_to_ni", ">="),
    "max_fcf_to_ni": ("fcf_to_ni", "<="),
    "min_fcf_yield": ("fcf_yield", ">="),
    "max_fcf_yield": ("fcf_yield", "<="),
    "min_market_cap": ("market_cap", ">="),
    "max_market_cap": ("market_cap", "<="),
    "min_ncav_to_market_cap": ("ncav_to_market_cap", ">="),
    "max_ncav_to_market_cap": ("ncav_to_market_cap", "<="),
    "min_p_fcf": ("p_fcf", ">="),
    "max_p_fcf": ("p_fcf", "<="),
    "min_pe_ttm": ("pe_ttm", ">="),
    "max_pe_ttm": ("pe_ttm", "<="),
    "min_p_book": ("p_book", ">="),
    "max_p_book": ("p_book", "<"),
    "min_ev_ebitda": ("ev_ebitda", ">="),
    "max_ev_ebitda": ("ev_ebitda", "<="),
    "min_ev_ebit": ("ev_ebit", ">="),
    "max_ev_ebit": ("ev_ebit", "<="),
    "min_price_return_5y": ("price_return_5y", ">="),
    "max_price_return_5y": ("price_return_5y", "<="),
    "min_pct_above_52w_low": ("pct_above_52w_low", ">="),
    "max_pct_above_52w_low": ("pct_above_52w_low", "<="),
    "min_peg": ("peg", ">="),
    "max_peg": ("peg", "<"),
    "min_price_to_sma200": ("price_to_sma200", ">="),
    "max_price_to_sma200": ("price_to_sma200", "<"),
    "min_range_position_52w": ("range_position_52w", ">="),
    "max_range_position_52w": ("range_position_52w", "<="),
    "min_p_sales": ("p_sales", ">="),
    "max_p_sales": ("p_sales", "<="),
    "min_ev_sales": ("ev_sales", ">="),
    "max_ev_sales": ("ev_sales", "<="),
    "min_ev_fcf": ("ev_fcf", ">="),
    "max_ev_fcf": ("ev_fcf", "<="),
    "min_price_to_graham": ("price_to_graham", ">="),
    "max_price_to_graham": ("price_to_graham", "<="),
    "min_ebitda_margin": ("ebitda_margin", ">="),
    "max_ebitda_margin": ("ebitda_margin", "<="),
    "min_roce": ("roce", ">="),
    "max_roce": ("roce", "<="),
    "min_asset_turnover": ("asset_turnover", ">="),
    "max_asset_turnover": ("asset_turnover", "<="),
    "min_net_margin": ("net_margin", ">="),
    "max_net_margin": ("net_margin", "<="),
    "min_debt_to_equity": ("debt_to_equity", ">="),
    "max_debt_to_equity": ("debt_to_equity", "<="),
    "min_debt_to_assets": ("debt_to_assets", ">="),
    "max_debt_to_assets": ("debt_to_assets", "<="),
    "min_net_debt_to_ebitda": ("net_debt_to_ebitda", ">="),
    "max_net_debt_to_ebitda": ("net_debt_to_ebitda", "<="),
    "min_interest_coverage": ("interest_coverage", ">="),
    "max_interest_coverage": ("interest_coverage", "<="),
    "min_current_ratio": ("current_ratio", ">="),
    "max_current_ratio": ("current_ratio", "<="),
    "min_quick_ratio": ("quick_ratio", ">="),
    "max_quick_ratio": ("quick_ratio", "<="),
    "min_dividend_yield": ("dividend_yield", ">="),
    "max_dividend_yield": ("dividend_yield", "<="),
    "min_payout_ratio": ("payout_ratio", ">="),
    "max_payout_ratio": ("payout_ratio", "<="),
    "min_revenue_yoy": ("revenue_yoy", ">="),
    "max_revenue_yoy": ("revenue_yoy", "<="),
}

_ADDITIONAL_NUMERIC_FILTER_FIELDS = (
    "price",
    "enterprise_value",
    "shares_outstanding",
    "fifty_two_week_low",
    "fifty_two_week_high",
    "sma_200",
    "p_ocf",
    "price_to_ebitda",
    "price_to_tangible_book",
    "ev_earnings",
    "fcf_ev_yield",
    "owner_earnings_yield",
    "sbc_to_revenue",
    "debt_to_fcf",
    "net_debt_to_equity",
    "net_debt_to_fcf",
    "dividend_per_share",
    "shareholder_yield",
    "shares_change_yoy",
    "revenue",
    "gross_profit",
    "operating_income",
    "net_income",
    "eps_diluted",
    "ebitda",
    "operating_cash_flow",
    "depreciation_amortization",
    "capital_expenditures",
    "free_cash_flow",
    "fcf_per_share",
    "stock_based_compensation",
    "research_development",
    "total_cash",
    "total_debt",
    "cash_to_market_cap",
    "total_assets",
    "total_equity",
    "book_value_per_share",
    "tangible_book_value",
    "tangible_book_per_share",
    "goodwill_and_intangibles",
    "current_assets",
    "current_liabilities",
    "long_term_assets",
    "long_term_liabilities",
    "total_liabilities",
    "working_capital",
    "property_plant_equipment",
)
for _field in _ADDITIONAL_NUMERIC_FILTER_FIELDS:
    _OVERRIDE_FIELDS[f"min_{_field}"] = (_field, ">=")
    _OVERRIDE_FIELDS[f"max_{_field}"] = (_field, "<=")


def _overrides_from_request(
    request: Request,
    declared_values: dict[str, Any],
) -> dict[str, float]:
    """Read declared and catalog-driven numeric filters from the query string."""
    overrides: dict[str, float] = {}
    for param, (field, cmp) in _OVERRIDE_FIELDS.items():
        raw = declared_values.get(param)
        if raw is None:
            raw = request.query_params.get(param)
        if raw is None or raw == "":
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail=f"{param} must be numeric")
        if not math.isfinite(value):
            raise HTTPException(status_code=422, detail=f"{param} must be finite")
        overrides[f"{field}:{cmp}"] = value
    return overrides

# Emit scan progress every N completions (1 = live counter; lines are tiny NDJSON).
_STREAM_PROGRESS_INTERVAL = 1
_INTL_STREAM_WORKERS = 1
_INTL_ROW_TIMEOUT_SEC = 120.0
_INTL_FETCH_RETRIES = 4
_INTL_RETRY_DELAY_SEC = 1.0
_INTL_FIXED_DELAY_SEC = 0.35


def _ndjson_line(obj: Any) -> bytes:
    return (json.dumps(_sanitize_json(obj)) + "\n").encode("utf-8")


async def _intl_row_uncached(
    ticker: str, market_hint: str | None = None
) -> dict[str, Any] | None:
    """Intl screener row without memoization.

    Avoid caching temporary Yahoo misses (None), so retries can recover.
    ``market_hint='otc'`` lets suffix-less US OTC symbols use the Yahoo path.
    """
    region = yf_intl_region(ticker)
    if not region and market_hint == "otc":
        region = "otc"
    if not region:
        return None

    def _intl_row_sync() -> dict[str, Any] | None:
        row = intl_screener_row(ticker, region)
        if row is None:
            return None
        if region == "kr":
            nk = korea_krx_name_for_symbol(ticker)
            if nk:
                row["name_kr"] = nk
                row["name"] = nk
        elif region in ("jp", "ca", "eu"):
            nl = intl_listing_display_name(region, ticker)
            if nl:
                row["name_listing"] = nl
                row["name"] = nl
        row["spinoff_curated"] = 1.0 if ticker in SPINOFF_CURATED_TICKERS else None
        row["hf_ideas_q4_2025"] = 1.0 if ticker in HF_IDEAS_Q4_2025_TICKERS else None
        return row

    return await asyncio.to_thread(_intl_row_sync)


async def _fetch_intl_row_with_retry(
    ticker: str,
    *,
    timeout_sec: float = _INTL_ROW_TIMEOUT_SEC,
    retries: int = _INTL_FETCH_RETRIES,
    market_hint: str | None = None,
) -> tuple[dict[str, Any] | None, int, str | None]:
    attempts = 0
    last_error: str | None = None
    for _ in range(retries):
        attempts += 1
        _screener_log(f"{ticker} yfinance start attempt={attempts}/{retries}")
        try:
            row = await asyncio.wait_for(
                _intl_row_uncached(ticker, market_hint), timeout=timeout_sec
            )
            if row is not None:
                _screener_log(f"{ticker} yfinance ok attempt={attempts}/{retries}")
                return row, attempts, None
            last_error = "empty payload"
            _screener_log(
                f"{ticker} yfinance empty attempt={attempts}/{retries} yahoo_refused=unknown"
            )
        except asyncio.TimeoutError:
            last_error = "timeout"
            _screener_log(
                f"{ticker} yfinance timeout attempt={attempts}/{retries} yahoo_refused=unknown"
            )
        except Exception as exc:
            last_error = f"{exc.__class__.__name__}: {exc}"
            refused = "yes" if _looks_like_yahoo_refusal(last_error) else "no"
            _screener_log(
                f"{ticker} yfinance error attempt={attempts}/{retries} "
                f"yahoo_refused={refused} error={last_error}"
            )
        if attempts < retries:
            await asyncio.sleep(_INTL_RETRY_DELAY_SEC)
    refused = "yes" if _looks_like_yahoo_refusal(last_error) else "no"
    if last_error in {"empty payload", "timeout"}:
        refused = "unknown"
    _screener_log(
        f"{ticker} yfinance failed attempts={attempts}/{retries} "
        f"yahoo_refused={refused} last_error={last_error}"
    )
    return None, attempts, last_error


@router.get("/stream")
async def run_screener_stream(
    request: Request,
    strategy: str | None = Query(None, description="Strategy slug (see /api/screener/strategies)"),
    tickers: str | None = Query(None, description="Comma-separated override universe"),
    limit: int = Query(12000, ge=1, le=12000),
    only_net_cash: bool = Query(False),
    live: bool = Query(
        False,
        description="Force a live SEC/Yahoo scan even when the local fundamentals DB has rows.",
    ),
    min_roic: float | None = None,
    max_roic: float | None = None,
    min_ebit_margin: float | None = None,
    max_ebit_margin: float | None = None,
    min_roe: float | None = None,
    max_roe: float | None = None,
    min_fcf_margin: float | None = None,
    max_fcf_margin: float | None = None,
    min_gross_margin: float | None = None,
    max_gross_margin: float | None = None,
    min_revenue_3y: float | None = None,
    max_revenue_3y: float | None = None,
    min_eps_3y: float | None = None,
    max_eps_3y: float | None = None,
    min_fcf_3y: float | None = None,
    max_fcf_3y: float | None = None,
    min_fcf_5y: float | None = None,
    max_fcf_5y: float | None = None,
    min_fcf_positive_yoy_years: float | None = None,
    max_fcf_positive_yoy_years: float | None = None,
    min_fcf_to_ni: float | None = None,
    max_fcf_to_ni: float | None = None,
    min_fcf_yield: float | None = None,
    max_fcf_yield: float | None = None,
    min_market_cap: float | None = None,
    max_market_cap: float | None = None,
    min_ncav_to_market_cap: float | None = None,
    max_ncav_to_market_cap: float | None = None,
    min_p_fcf: float | None = None,
    max_p_fcf: float | None = None,
    min_pe_ttm: float | None = None,
    max_pe_ttm: float | None = None,
    min_p_book: float | None = None,
    max_p_book: float | None = None,
    min_ev_ebitda: float | None = None,
    max_ev_ebitda: float | None = None,
    min_ev_ebit: float | None = None,
    max_ev_ebit: float | None = None,
    min_price_return_5y: float | None = None,
    max_price_return_5y: float | None = None,
    min_pct_above_52w_low: float | None = None,
    max_pct_above_52w_low: float | None = None,
    min_peg: float | None = None,
    max_peg: float | None = None,
    min_price_to_sma200: float | None = None,
    max_price_to_sma200: float | None = None,
    min_range_position_52w: float | None = None,
    max_range_position_52w: float | None = None,
    min_p_sales: float | None = None,
    max_p_sales: float | None = None,
    min_ev_sales: float | None = None,
    max_ev_sales: float | None = None,
    min_ev_fcf: float | None = None,
    max_ev_fcf: float | None = None,
    min_price_to_graham: float | None = None,
    max_price_to_graham: float | None = None,
    min_ebitda_margin: float | None = None,
    max_ebitda_margin: float | None = None,
    min_net_margin: float | None = None,
    max_net_margin: float | None = None,
    min_roce: float | None = None,
    max_roce: float | None = None,
    min_asset_turnover: float | None = None,
    max_asset_turnover: float | None = None,
    min_debt_to_equity: float | None = None,
    max_debt_to_equity: float | None = None,
    min_debt_to_assets: float | None = None,
    max_debt_to_assets: float | None = None,
    min_net_debt_to_ebitda: float | None = None,
    max_net_debt_to_ebitda: float | None = None,
    min_interest_coverage: float | None = None,
    max_interest_coverage: float | None = None,
    min_current_ratio: float | None = None,
    max_current_ratio: float | None = None,
    min_quick_ratio: float | None = None,
    max_quick_ratio: float | None = None,
    min_dividend_yield: float | None = None,
    max_dividend_yield: float | None = None,
    min_payout_ratio: float | None = None,
    max_payout_ratio: float | None = None,
    min_revenue_yoy: float | None = None,
    max_revenue_yoy: float | None = None,
    revenue_cagr_years: int | None = None,
    min_revenue_cagr: float | None = None,
    max_revenue_cagr: float | None = None,
    eps_cagr_years: int | None = None,
    min_eps_cagr: float | None = None,
    max_eps_cagr: float | None = None,
    fcf_cagr_years: int | None = None,
    min_fcf_cagr: float | None = None,
    max_fcf_cagr: float | None = None,
    ebitda_cagr_years: int | None = None,
    min_ebitda_cagr: float | None = None,
    max_ebitda_cagr: float | None = None,
    share_buyback_years: int | None = None,
    min_share_buyback: float | None = None,
    max_share_buyback: float | None = None,
    country: str = Query(
        "sec",
        description=(
            "Market: sec = SEC EDGAR registry only (universe.txt). "
            "kr = full KRX listing + Hangul names (cached 24h); "
            "jp = TSE via FinanceDataReader; ca = TSX + TSX-V JSON; "
            "eu = STOXX 600 + major EU index constituents (Wikipedia), cached 24h — "
            "each merges universe_intl.txt + universe_<region>.txt."
        ),
    ),
) -> StreamingResponse:
    """Run the screener and stream NDJSON events as rows finish (completion order).

    Lines are JSON objects:
    - ``{"type":"status","phase":"universe",...}`` — sent immediately while the ticker list loads
    - ``{"type":"meta",...}`` — universe sizes and filter snapshot
    - ``{"type":"progress","processed", "total"}`` — periodic scan progress
    - ``{"type":"pass","row":{...}}`` — one row that passed filters (same shape as batch API)
    - ``{"type":"done","scanned_size","matches"}`` — stream complete
    """
    if strategy:
        applied_strategy = get_strategy(strategy)
        if applied_strategy is None:
            raise HTTPException(status_code=404, detail=f"Unknown strategy '{strategy}'")
    else:
        applied_strategy = None

    markets = _parse_markets(country)
    market_label = ",".join(markets)

    overrides = _overrides_from_request(request, locals())

    # Year-windowed filters apply in both custom and strategy mode.
    windowed_filters = _windowed_filters_from_params(locals())

    ad_hoc: list[Filter] = []
    if not applied_strategy:
        for key, thr in overrides.items():
            field, cmp = key.split(":", 1)
            ad_hoc.append(Filter(field, cmp, thr, f"{field} {cmp} {thr}"))

    def passes_row(row: dict[str, Any]) -> dict[str, Any] | None:
        if only_net_cash and (row.get("net_cash") or 0) <= 0:
            return None
        if windowed_filters and not all(f.passes(row.get(f.field)) for f in windowed_filters):
            return None
        if applied_strategy:
            if not applied_strategy.passes_filters(row, overrides):
                return None
            return dict(row)
        if ad_hoc:
            if not all(_passes_custom_filter(f, row) for f in ad_hoc):
                return None
        return dict(row)

    async def ndjson_events():
        # Flush bytes immediately so proxies / browsers do not time out while KRX / Yahoo lists load.
        yield _ndjson_line(
            {
                "type": "status",
                "phase": "universe",
                "message": "Loading ticker universe…",
                "market": market_label,
            }
        )

        # DB-fast path: markets whose fundamentals are already ingested locally
        # serve straight from SQLite — no SEC/Yahoo traffic, instant results.
        # An explicit ``tickers`` override or ``live=true`` forces a live scan.
        db_rows_by_market: dict[str, list[dict[str, Any]]] = {}
        if not live and not tickers:
            for mkt in markets:
                rows = await _db_rows_for_market(mkt)
                if rows:
                    db_rows_by_market[mkt] = rows[:limit]
        live_markets = [m for m in markets if m not in db_rows_by_market]

        # Load each live market's universe up front, so totals are known.
        market_slices: list[tuple[str, list[str]]] = []
        total_universe_size = sum(len(r) for r in db_rows_by_market.values())
        for mkt in live_markets:
            uni = await universe_for_screener(mkt, tickers)
            total_universe_size += len(uni)
            market_slices.append((mkt, uni[:limit]))
        scanned_total = sum(len(s) for _, s in market_slices) + sum(
            len(r) for r in db_rows_by_market.values()
        )

        if scanned_total == 0:
            meta_empty = {
                "type": "meta",
                "universe_size": 0,
                "scanned_size": 0,
                "strategy": applied_strategy.to_dict() if applied_strategy else None,
                "overrides": overrides,
                "only_net_cash": only_net_cash,
                "has_scorer": False,
                "market": market_label,
                "note": (
                    "Universe is empty. For SEC, check backend/data/universe.txt. "
                    "For Korea or Japan, install finance-datareader (pip install -r requirements.txt) "
                    "and allow listing fetches; Canada needs tsx.com JSON reachability; "
                    "Europe needs Wikipedia tables + STOXX 600 parse. "
                    "Use universe_intl.txt / universe_<region>.txt as fallback or extras."
                ),
            }
            yield _ndjson_line(meta_empty)
            yield _ndjson_line({"type": "done", "scanned_size": 0, "matches": 0})
            return

        yield _ndjson_line(
            {
                "type": "meta",
                "universe_size": total_universe_size,
                "scanned_size": scanned_total,
                "strategy": applied_strategy.to_dict() if applied_strategy else None,
                "overrides": overrides,
                "only_net_cash": only_net_cash,
                "has_scorer": False,
                "market": market_label,
                "sources": {
                    mkt: ("db" if mkt in db_rows_by_market else "live") for mkt in markets
                },
            }
        )

        _HEARTBEAT_SEC = 20.0
        total_tasks = scanned_total
        processed = 0
        matches = 0
        yield _ndjson_line({"type": "progress", "processed": 0, "total": total_tasks})

        # Serve DB-backed markets first — pure local filtering, near-instant.
        for mkt, db_rows in db_rows_by_market.items():
            yield _ndjson_line(
                {
                    "type": "status",
                    "phase": "scan",
                    "market": mkt,
                    "message": f"Screening {len(db_rows):,} cached rows from the local database…",
                }
            )
            for i, row in enumerate(db_rows, start=1):
                processed += 1
                out_row = passes_row(row)
                if out_row is not None:
                    matches += 1
                    yield _ndjson_line({"type": "pass", "row": out_row})
                if i % 500 == 0:
                    yield _ndjson_line(
                        {"type": "progress", "processed": processed, "total": total_tasks}
                    )
                    await asyncio.sleep(0)
            yield _ndjson_line(
                {"type": "progress", "processed": processed, "total": total_tasks}
            )

        for mkt, scan_slice in market_slices:
            if not scan_slice:
                continue
            # Rows computed during a live scan warm the local fundamentals DB,
            # so the next run of this market can serve from SQLite.
            write_through: list[dict[str, Any]] = []

            if mkt != "sec":
                _ROW_TIMEOUT_SEC = 120.0
                for idx, t in enumerate(scan_slice, start=1):
                    yield _ndjson_line(
                        {
                            "type": "status",
                            "phase": "scan",
                            "market": mkt,
                            "ticker": t,
                            "message": f"Processing {t} ({idx}/{len(scan_slice)})…",
                        }
                    )
                    row, attempts, last_error = await _fetch_intl_row_with_retry(
                        t,
                        timeout_sec=_ROW_TIMEOUT_SEC,
                        market_hint=mkt,
                    )
                    processed += 1
                    yield _ndjson_line(
                        {"type": "progress", "processed": processed, "total": total_tasks}
                    )
                    if row is None:
                        err_hint = f" ({last_error})" if last_error else ""
                        yield _ndjson_line(
                            {
                                "type": "status",
                                "phase": "scan",
                                "market": mkt,
                                "ticker": t,
                                "message": f"Failed to retrieve {t} after {attempts} attempt(s){err_hint}",
                            }
                        )
                        if idx < len(scan_slice):
                            await asyncio.sleep(_INTL_FIXED_DELAY_SEC)
                        continue

                    write_through.append(row)
                    out_row = passes_row(row)
                    if out_row is not None:
                        matches += 1
                        yield _ndjson_line({"type": "pass", "row": out_row})
                    yield _ndjson_line(
                        {
                            "type": "status",
                            "phase": "scan",
                            "market": mkt,
                            "ticker": t,
                            "message": (
                                f"Retrieved {t} (attempt {attempts}) — "
                                + ("passed filters" if out_row is not None else "did not pass")
                            ),
                        }
                    )
                    if idx < len(scan_slice):
                        await asyncio.sleep(_INTL_FIXED_DELAY_SEC)
                if write_through:
                    try:
                        await bulk_upsert_fundamentals_rows(write_through, mkt)
                    except Exception:
                        pass
                continue

            # SEC: burst parallelism over EDGAR + Finnhub.
            sem = asyncio.Semaphore(5)
            _ROW_TIMEOUT_SEC = 180.0

            async def fetch_row(t: str) -> dict[str, Any] | None:
                async with sem:
                    try:
                        return await asyncio.wait_for(_row_for(t), timeout=_ROW_TIMEOUT_SEC)
                    except (asyncio.TimeoutError, Exception):
                        return None

            task_map: dict[asyncio.Task[dict[str, Any] | None], str] = {
                asyncio.create_task(fetch_row(t)): t for t in scan_slice
            }
            while task_map:
                done, _pending = await asyncio.wait(
                    task_map.keys(),
                    timeout=_HEARTBEAT_SEC,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if not done:
                    yield _ndjson_line(
                        {
                            "type": "heartbeat",
                            "processed": processed,
                            "total": total_tasks,
                            "market": mkt,
                        }
                    )
                    continue
                for fut in done:
                    task_map.pop(fut, None)
                    row = await fut
                    processed += 1
                    if processed % _STREAM_PROGRESS_INTERVAL == 0 or processed == total_tasks:
                        yield _ndjson_line(
                            {"type": "progress", "processed": processed, "total": total_tasks}
                        )
                    if not row:
                        continue
                    write_through.append(row)
                    out_row = passes_row(row)
                    if out_row is None:
                        continue
                    matches += 1
                    yield _ndjson_line({"type": "pass", "row": out_row})

            if write_through:
                try:
                    await bulk_upsert_fundamentals_rows(write_through, mkt)
                except Exception:
                    pass

        yield _ndjson_line({"type": "done", "scanned_size": scanned_total, "matches": matches})

    return StreamingResponse(
        ndjson_events(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("")
async def run_screener(
    request: Request,
    strategy: str | None = Query(None, description="Strategy slug (see /api/screener/strategies)"),
    tickers: str | None = Query(None, description="Comma-separated override universe"),
    limit: int = Query(12000, ge=1, le=12000),
    only_net_cash: bool = Query(False),
    live: bool = Query(
        False,
        description="Force a live SEC/Yahoo scan even when the local fundamentals DB has rows.",
    ),
    # Free-form overrides:
    min_roic: float | None = None,
    max_roic: float | None = None,
    min_ebit_margin: float | None = None,
    max_ebit_margin: float | None = None,
    min_roe: float | None = None,
    max_roe: float | None = None,
    min_fcf_margin: float | None = None,
    max_fcf_margin: float | None = None,
    min_gross_margin: float | None = None,
    max_gross_margin: float | None = None,
    min_revenue_3y: float | None = None,
    max_revenue_3y: float | None = None,
    min_eps_3y: float | None = None,
    max_eps_3y: float | None = None,
    min_fcf_3y: float | None = None,
    max_fcf_3y: float | None = None,
    min_fcf_5y: float | None = None,
    max_fcf_5y: float | None = None,
    min_fcf_positive_yoy_years: float | None = None,
    max_fcf_positive_yoy_years: float | None = None,
    min_fcf_to_ni: float | None = None,
    max_fcf_to_ni: float | None = None,
    min_fcf_yield: float | None = None,
    max_fcf_yield: float | None = None,
    min_market_cap: float | None = None,
    max_market_cap: float | None = None,
    min_ncav_to_market_cap: float | None = None,
    max_ncav_to_market_cap: float | None = None,
    min_p_fcf: float | None = None,
    max_p_fcf: float | None = None,
    min_pe_ttm: float | None = None,
    max_pe_ttm: float | None = None,
    min_p_book: float | None = None,
    max_p_book: float | None = None,
    min_ev_ebitda: float | None = None,
    max_ev_ebitda: float | None = None,
    min_ev_ebit: float | None = None,
    max_ev_ebit: float | None = None,
    min_price_return_5y: float | None = None,
    max_price_return_5y: float | None = None,
    min_pct_above_52w_low: float | None = None,
    max_pct_above_52w_low: float | None = None,
    min_peg: float | None = None,
    max_peg: float | None = None,
    min_price_to_sma200: float | None = None,
    max_price_to_sma200: float | None = None,
    min_range_position_52w: float | None = None,
    max_range_position_52w: float | None = None,
    min_p_sales: float | None = None,
    max_p_sales: float | None = None,
    min_ev_sales: float | None = None,
    max_ev_sales: float | None = None,
    min_ev_fcf: float | None = None,
    max_ev_fcf: float | None = None,
    min_price_to_graham: float | None = None,
    max_price_to_graham: float | None = None,
    min_ebitda_margin: float | None = None,
    max_ebitda_margin: float | None = None,
    min_net_margin: float | None = None,
    max_net_margin: float | None = None,
    min_roce: float | None = None,
    max_roce: float | None = None,
    min_asset_turnover: float | None = None,
    max_asset_turnover: float | None = None,
    min_debt_to_equity: float | None = None,
    max_debt_to_equity: float | None = None,
    min_debt_to_assets: float | None = None,
    max_debt_to_assets: float | None = None,
    min_net_debt_to_ebitda: float | None = None,
    max_net_debt_to_ebitda: float | None = None,
    min_interest_coverage: float | None = None,
    max_interest_coverage: float | None = None,
    min_current_ratio: float | None = None,
    max_current_ratio: float | None = None,
    min_quick_ratio: float | None = None,
    max_quick_ratio: float | None = None,
    min_dividend_yield: float | None = None,
    max_dividend_yield: float | None = None,
    min_payout_ratio: float | None = None,
    max_payout_ratio: float | None = None,
    min_revenue_yoy: float | None = None,
    max_revenue_yoy: float | None = None,
    revenue_cagr_years: int | None = None,
    min_revenue_cagr: float | None = None,
    max_revenue_cagr: float | None = None,
    eps_cagr_years: int | None = None,
    min_eps_cagr: float | None = None,
    max_eps_cagr: float | None = None,
    fcf_cagr_years: int | None = None,
    min_fcf_cagr: float | None = None,
    max_fcf_cagr: float | None = None,
    ebitda_cagr_years: int | None = None,
    min_ebitda_cagr: float | None = None,
    max_ebitda_cagr: float | None = None,
    share_buyback_years: int | None = None,
    min_share_buyback: float | None = None,
    max_share_buyback: float | None = None,
    country: str = Query(
        "sec",
        description=(
            "Market: sec = SEC EDGAR registry only (universe.txt). "
            "kr = full KRX listing + Hangul names (cached 24h); "
            "jp = TSE via FinanceDataReader; ca = TSX + TSX-V JSON; "
            "eu = STOXX 600 + major EU index constituents (Wikipedia), cached 24h — "
            "each merges universe_intl.txt + universe_<region>.txt."
        ),
    ),
) -> dict[str, Any]:
    markets = _parse_markets(country)
    market_label = ",".join(markets)
    total_universe_size = 0
    scanned_size = 0
    rows: list[dict[str, Any]] = []
    sources: dict[str, str] = {}
    for mkt in markets:
        if not live and not tickers:
            db_rows = await _db_rows_for_market(mkt)
            if db_rows:
                db_rows = db_rows[:limit]
                total_universe_size += len(db_rows)
                scanned_size += len(db_rows)
                rows.extend(db_rows)
                sources[mkt] = "db"
                continue
        universe = await universe_for_screener(mkt, tickers)
        total_universe_size += len(universe)
        universe = universe[:limit]
        scanned_size += len(universe)
        live_rows = await _gather_rows(universe, market=mkt)
        rows.extend(live_rows)
        sources[mkt] = "live"
        if live_rows:
            try:
                await bulk_upsert_fundamentals_rows(live_rows, mkt)
            except Exception:
                pass
    if total_universe_size == 0:
        return _sanitize_json(
            {
                "results": [],
                "universe_size": 0,
                "market": market_label,
                "note": (
                    "Universe is empty. For SEC, check backend/data/universe.txt. "
                    "For Korea or Japan, install finance-datareader (pip install -r requirements.txt) "
                    "and allow listing fetches; Canada needs tsx.com JSON reachability; "
                    "Europe needs Wikipedia tables + STOXX 600 parse. "
                    "Use universe_intl.txt / universe_<region>.txt as fallback or extras."
                ),
            }
        )

    overrides = _overrides_from_request(request, locals())

    windowed_filters = _windowed_filters_from_params(locals())

    applied_strategy: Strategy | None = None
    if strategy:
        applied_strategy = get_strategy(strategy)
        if applied_strategy is None:
            raise HTTPException(status_code=404, detail=f"Unknown strategy '{strategy}'")
        filtered = [
            dict(row)
            for row in rows
            if applied_strategy.passes_filters(row, overrides=overrides)
        ]
        filtered.sort(key=lambda r: str(r.get("ticker") or ""))
    else:
        # No strategy: apply overrides as an ad-hoc filter set.
        ad_hoc: list[Filter] = []
        for key, thr in overrides.items():
            field, cmp = key.split(":", 1)
            ad_hoc.append(Filter(field, cmp, thr, f"{field} {cmp} {thr}"))
        def passes(r: dict[str, Any]) -> bool:
            return all(_passes_custom_filter(f, r) for f in ad_hoc)
        filtered = [r for r in rows if passes(r)]
        filtered.sort(key=lambda r: str(r.get("ticker") or ""))

    if windowed_filters:
        filtered = [
            r for r in filtered if all(f.passes(r.get(f.field)) for f in windowed_filters)
        ]

    if only_net_cash:
        filtered = [r for r in filtered if (r.get("net_cash") or 0) > 0]

    payload: dict[str, Any] = {
        "results": filtered,
        "universe_size": total_universe_size,
        "scanned_size": scanned_size,
        "strategy": applied_strategy.to_dict() if applied_strategy else None,
        "overrides": overrides,
        "market": market_label,
        "sources": sources,
    }
    return _sanitize_json(payload)
