"""Bulk Yahoo universes + listing names for Japan, Canada, and Europe.

Japan uses FinanceDataReader ``StockListing('TSE')`` (Naver-sourced TSE list).

Canada uses TSX / TSX-V JSON directory endpoints on tsx.com.

Europe merges (1) major index tables from Wikipedia whose ``Ticker`` column is
already Yahoo-shaped (Euro Stoxx 50, DAX, …), (2) FTSE 100 EPICs + ``.L``, and
(3) STOXX Europe 600 constituents with a country→suffix map. This is broad but
not literally every European listing; use ``universe_intl.txt`` / ``universe_eu.txt``
for extras.

Caches are disk-backed (24h TTL); empty fetches are not persisted.
"""
from __future__ import annotations

import asyncio
import io
import re
from typing import Any

import httpx
import pandas as pd

from ..cache import get as cache_get
from ..cache import set_ as cache_set
from .yf_international import yf_intl_region

_CACHE_TTL_SEC = 24 * 3600

JP_CACHE_KEY = "intl:jp_bundle:v1"
CA_CACHE_KEY = "intl:ca_bundle:v1"
EU_CACHE_KEY = "intl:eu_bundle:v1"

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

_STOXX600_COUNTRY_SUFFIX: dict[str, str] = {
    "United Kingdom": ".L",
    "France": ".PA",
    "Germany": ".DE",
    "Switzerland": ".SW",
    "Sweden": ".ST",
    "Spain": ".MC",
    "Netherlands": ".AS",
    "Italy": ".MI",
    "Finland": ".HE",
    "Belgium": ".BR",
    "Norway": ".OL",
    "Denmark": ".CO",
    "Austria": ".VI",
    "Ireland": ".IR",
    "Portugal": ".LS",
    "Luxembourg": ".LU",
    "Poland": ".WA",
    "Greece": ".AT",
}

_EU_WIKI_RAW_URLS: tuple[str, ...] = (
    "https://en.wikipedia.org/wiki/Euro_Stoxx_50",
    "https://en.wikipedia.org/wiki/DAX",
    "https://en.wikipedia.org/wiki/AEX_index",
    "https://en.wikipedia.org/wiki/IBEX_35",
    "https://en.wikipedia.org/wiki/FTSE_MIB",
    "https://en.wikipedia.org/wiki/OMX_Stockholm_30",
    "https://en.wikipedia.org/wiki/Swiss_Market_Index",
    "https://en.wikipedia.org/wiki/OMX_Helsinki_25",
)

_EU_WIKI_SUFFIX_PAGES: tuple[tuple[str, str], ...] = (
    ("https://en.wikipedia.org/wiki/FTSE_100_Index", ".L"),
)


def _persist_bundle(key: str, bundle: dict[str, Any] | None) -> dict[str, Any] | None:
    if bundle and len(bundle.get("symbols") or []) > 0:
        cache_set(key, bundle, ttl=_CACHE_TTL_SEC)
    return bundle


def _get_bundle(key: str, factory: Any) -> dict[str, Any] | None:
    hit = cache_get(key)
    if hit is not None:
        return hit  # type: ignore[return-value]
    return _persist_bundle(key, factory())


def _read_wikipedia_tables(url: str) -> list[Any]:
    r = httpx.get(url, headers={"User-Agent": _USER_AGENT}, timeout=90)
    r.raise_for_status()
    return pd.read_html(io.StringIO(r.text))


def _parse_wiki_ticker_tables(url: str) -> list[tuple[str, str]]:
    """Return (raw_ticker, company_name) from first usable table per URL."""
    out: list[tuple[str, str]] = []
    try:
        dfs = _read_wikipedia_tables(url)
    except Exception:
        return out
    seen: set[str] = set()
    for d in dfs:
        cols = [str(c).strip() for c in d.columns]
        cols_lower = [c.lower() for c in cols]
        if "ticker" not in cols_lower:
            continue
        ticker_col = d.columns[cols_lower.index("ticker")]
        name_col = None
        for label in ("company", "name"):
            if label in cols_lower:
                name_col = d.columns[cols_lower.index(label)]
                break
        for _, row in d.iterrows():
            v = row[ticker_col]
            if pd.isna(v):
                continue
            raw_t = str(v).strip()
            if not raw_t or raw_t.lower() == "ticker":
                continue
            if raw_t in seen:
                continue
            seen.add(raw_t)
            nm = ""
            if name_col is not None:
                nv = row[name_col]
                if not pd.isna(nv):
                    nm = str(nv).strip()
            out.append((raw_t, nm))
    return out


def _epic_with_suffix(epic: str, suffix: str) -> str:
    e = epic.strip().upper().rstrip(".")
    if suffix == ".L":
        e = e.replace(".", "-")
    return f"{e}{suffix}"


def _stoxx600_row_to_yahoo(ticker: str, country: str) -> str | None:
    raw = str(ticker).strip().upper().rstrip(".")
    country = str(country).strip()
    if not raw:
        return None
    candidate = raw
    if yf_intl_region(candidate) == "eu":
        return candidate
    if country == "United Kingdom":
        return _epic_with_suffix(raw, ".L")
    suf = _STOXX600_COUNTRY_SUFFIX.get(country)
    if suf is None:
        return None
    return f"{raw}{suf}"


def fetch_japan_bundle_sync() -> dict[str, Any] | None:
    try:
        import FinanceDataReader as fdr
    except ImportError:
        return None
    try:
        df = fdr.StockListing("TSE")
    except Exception:
        return None
    if df is None or getattr(df, "empty", True) or "Symbol" not in df.columns:
        return None
    sym_col = "Symbol"
    name_col = "Name" if "Name" in df.columns else None
    symbols: set[str] = set()
    names: dict[str, str] = {}
    for _, row in df.iterrows():
        code = str(row[sym_col]).strip().upper()
        if not code:
            continue
        y = f"{code}.T"
        if yf_intl_region(y) != "jp":
            continue
        symbols.add(y)
        if name_col:
            v = row[name_col]
            if not pd.isna(v):
                nm = str(v).strip()
                if nm:
                    names[y] = nm
    if not symbols:
        return None
    return {"symbols": sorted(symbols), "names": names}


def fetch_canada_bundle_sync() -> dict[str, Any] | None:
    symbols: set[str] = set()
    names: dict[str, str] = {}

    def ingest(market: str) -> None:
        url = f"https://www.tsx.com/json/company-directory/search/{market}/^"
        try:
            r = httpx.get(url, headers={"User-Agent": _USER_AGENT}, timeout=120)
            r.raise_for_status()
            js = r.json()
        except Exception:
            return
        for item in js.get("results") or []:
            sym = str(item.get("symbol") or "").strip().upper()
            nm = str(item.get("name") or "").strip()
            if not sym:
                continue
            base = sym.replace(".", "-")
            sfx = ".TO" if market == "tsx" else ".V"
            y = f"{base}{sfx}"
            if yf_intl_region(y) != "ca":
                continue
            symbols.add(y)
            if nm:
                names[y] = nm

    ingest("tsx")
    ingest("tsxv")
    if not symbols:
        return None
    return {"symbols": sorted(symbols), "names": names}


def fetch_europe_bundle_sync() -> dict[str, Any] | None:
    symbols: set[str] = set()
    names: dict[str, str] = {}

    def add_sym(y: str, nm: str = "") -> None:
        y = y.strip().upper()
        if yf_intl_region(y) != "eu":
            return
        symbols.add(y)
        if nm:
            prev = names.get(y)
            if not prev or len(nm) > len(prev):
                names[y] = nm

    # Wikipedia index constituents (tickers already Yahoo-shaped)
    for url in _EU_WIKI_RAW_URLS:
        for raw_t, nm in _parse_wiki_ticker_tables(url):
            t = raw_t.strip().upper()
            if not t or not re.match(r"^[A-Z0-9][A-Z0-9\-\.]*\.[A-Z]{1,6}$", t):
                continue
            add_sym(t, nm)

    # FTSE 100 EPICs
    for url, sfx in _EU_WIKI_SUFFIX_PAGES:
        for raw_t, nm in _parse_wiki_ticker_tables(url):
            y = _epic_with_suffix(raw_t, sfx)
            add_sym(y, nm)

    # STOXX Europe 600
    try:
        dfs = _read_wikipedia_tables("https://en.wikipedia.org/wiki/STOXX_Europe_600")
    except Exception:
        dfs = []
    for d in dfs:
        cols_lower = [str(c).lower() for c in d.columns]
        if "ticker" in cols_lower and "country" in cols_lower:
            ti = d.columns[cols_lower.index("ticker")]
            ci = d.columns[cols_lower.index("country")]
            ni = None
            if "company" in cols_lower:
                ni = d.columns[cols_lower.index("company")]
            for _, row in d.iterrows():
                y = _stoxx600_row_to_yahoo(str(row[ti]), str(row[ci]))
                if not y:
                    continue
                nm = ""
                if ni is not None:
                    v = row[ni]
                    if not pd.isna(v):
                        nm = str(v).strip()
                add_sym(y, nm)
            break

    if not symbols:
        return None
    return {"symbols": sorted(symbols), "names": names}


def japan_listing_bundle() -> dict[str, Any] | None:
    return _get_bundle(JP_CACHE_KEY, fetch_japan_bundle_sync)


def canada_listing_bundle() -> dict[str, Any] | None:
    return _get_bundle(CA_CACHE_KEY, fetch_canada_bundle_sync)


def europe_listing_bundle() -> dict[str, Any] | None:
    return _get_bundle(EU_CACHE_KEY, fetch_europe_bundle_sync)


def japan_yahoo_symbols_cached() -> list[str]:
    b = japan_listing_bundle()
    return list(b["symbols"]) if b else []


def canada_yahoo_symbols_cached() -> list[str]:
    b = canada_listing_bundle()
    return list(b["symbols"]) if b else []


def europe_yahoo_symbols_cached() -> list[str]:
    b = europe_listing_bundle()
    return list(b["symbols"]) if b else []


async def japan_yahoo_symbols() -> list[str]:
    return await asyncio.to_thread(japan_yahoo_symbols_cached)


async def canada_yahoo_symbols() -> list[str]:
    return await asyncio.to_thread(canada_yahoo_symbols_cached)


async def europe_yahoo_symbols() -> list[str]:
    return await asyncio.to_thread(europe_yahoo_symbols_cached)


def intl_listing_display_name(region: str, symbol: str) -> str | None:
    """Localized / official listing name from bundled metadata (jp / ca / eu)."""
    sym = symbol.upper().strip()
    r = region.lower()
    b: dict[str, Any] | None = None
    if r == "jp":
        b = japan_listing_bundle()
    elif r == "ca":
        b = canada_listing_bundle()
    elif r == "eu":
        b = europe_listing_bundle()
    if not b:
        return None
    nm = (b.get("names") or {}).get(sym)
    return nm if nm else None
