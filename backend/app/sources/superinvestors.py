"""Superinvestor portfolios sourced from SEC Form 13F-HR filings.

Institutional managers with over $100M in qualifying assets must file a Form
13F-HR every quarter listing their US-listed long holdings. We read those
filings straight from EDGAR for a curated set of well-known value investors
and expose a normalized portfolio (holding, value, shares, weight).

Pipeline per manager:
  1. ``submissions`` -> find the most recent ``13F-HR`` accession + period.
  2. Filing ``index.json`` -> locate the information-table XML document.
  3. Parse the info table -> aggregate by issuer/cusip, compute weights.
  4. Best-effort map CUSIP/issuer-name -> ticker so rows can deep-link to a
     equity sheet (concentrated mega-cap portfolios map cleanly; the rest fall
     back to the reported issuer name).

13F values have been reported in whole dollars since 2023, which is all we
ever read here (we only fetch the latest filing), so no unit scaling is done.
"""
from __future__ import annotations

import asyncio
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

import httpx

from .. import cache
from ..cache import TTL_FILINGS, amemoize
from .sec import SEC_BASE, _www_headers, submissions, ticker_map

# Wall-clock of the last full 13F refresh (epoch ms), persisted in the disk cache.
_REFRESHED_AT_KEY = "sec:13f:refreshed_at"


@dataclass(slots=True)
class Investor:
    slug: str
    name: str          # person / fund principal
    manager: str       # filing entity name
    cik: str           # zero-padded 10-digit CIK
    blurb: str = ""


# Curated set of value investors with public 13F filings.
INVESTORS: list[Investor] = [
    Investor(
        slug="berkshire-hathaway",
        name="Warren Buffett",
        manager="Berkshire Hathaway Inc",
        cik="0001067983",
        blurb="The original compounding machine — concentrated, long-duration ownership.",
    ),
    Investor(
        slug="pershing-square",
        name="Bill Ackman",
        manager="Pershing Square Capital Management",
        cik="0001336528",
        blurb="Concentrated, activist bets on high-quality, simple, predictable businesses.",
    ),
    Investor(
        slug="tci",
        name="Chris Hohn",
        manager="TCI Fund Management",
        cik="0001647251",
        blurb="Long-term, highly concentrated positions in moaty infrastructure & platforms.",
    ),
    Investor(
        slug="duquesne",
        name="Stanley Druckenmiller",
        manager="Duquesne Family Office",
        cik="0001536411",
        blurb="Macro-aware, high-conviction equity positioning with rapid adaptation.",
    ),
    Investor(
        slug="himalaya",
        name="Li Lu",
        manager="Himalaya Capital Management",
        cik="0001709323",
        blurb="Munger's only outside manager — deep value, patient capital.",
    ),
    Investor(
        slug="daily-journal",
        name="Charlie Munger",
        manager="Daily Journal Corporation",
        cik="0000783412",
        blurb="Munger's marketable-securities sleeve at Daily Journal Corp.",
    ),
    Investor(
        slug="baupost",
        name="Seth Klarman",
        manager="Baupost Group LLC/MA",
        cik="0001061768",
        blurb="Classic deep-value approach with downside protection and concentrated sizing.",
    ),
    Investor(
        slug="gotham",
        name="Joel Greenblatt",
        manager="Gotham Asset Management, LLC",
        cik="0001510387",
        blurb="Magic-Formula lineage with broad, systematic value exposure.",
    ),
    Investor(
        slug="dalal-street",
        name="Mohnish Pabrai",
        manager="Dalal Street, LLC",
        cik="0001549575",
        blurb="Dhandho-style concentrated value investing focused on asymmetric outcomes.",
    ),
    Investor(
        slug="appaloosa",
        name="David Tepper",
        manager="Appaloosa LP",
        cik="0001656456",
        blurb="Opportunistic, macro-aware value investing across concentrated US positions.",
    ),
    Investor(
        slug="oaktree",
        name="Howard Marks",
        manager="Oaktree Capital Management LP",
        cik="0000949509",
        blurb="Credit-minded contrarian value discipline applied to listed equities.",
    ),
    Investor(
        slug="aquamarine",
        name="Guy Spier",
        manager="Aquamarine Capital Management, LLC",
        cik="0001404599",
        blurb="Buffett-style quality value investing through a concentrated long-only lens.",
    ),
    Investor(
        slug="soros",
        name="George Soros",
        manager="Soros Fund Management LLC",
        cik="0001029160",
        blurb="Reflexive, macro-informed positioning expressed through a global US book.",
    ),
]

INVESTOR_BY_SLUG: dict[str, Investor] = {i.slug: i for i in INVESTORS}


# Curated CUSIP -> ticker for common large-cap holdings of these managers,
# where issuer-name matching is ambiguous (multiple share classes,
# abbreviations). Only verified CUSIPs belong here; the name-match fallback
# handles everything else.
_CUSIP_TICKER: dict[str, str] = {
    "037833100": "AAPL",   # Apple
    "02079K107": "GOOG",   # Alphabet Cap Stk Cl C
    "02079K305": "GOOGL",  # Alphabet Cl A
    "594918104": "MSFT",   # Microsoft
    "023135106": "AMZN",   # Amazon
    "67066G104": "NVDA",   # Nvidia
    "30303M102": "META",   # Meta Platforms Cl A
    "060505104": "BAC",    # Bank of America
    "025816109": "AXP",    # American Express
    "191216100": "KO",     # Coca-Cola
    "166764100": "CVX",    # Chevron
    "717081103": "PFE",    # Pfizer
    "92826C839": "V",      # Visa Cl A
    "57636Q104": "MA",     # Mastercard
    "615369105": "MCO",    # Moody's
    "78409V104": "SPGI",   # S&P Global
    "369604301": "GE",     # GE Aerospace
    "136375102": "CNI",    # Canadian National Railway
    "13646K108": "CP",     # Canadian Pacific Kansas City
    "742718109": "PG",     # Procter & Gamble
    "931142103": "WMT",    # Walmart
    "713448108": "PEP",    # PepsiCo
    "00287Y109": "ABBV",   # AbbVie
    "478160104": "JNJ",    # Johnson & Johnson
    "92343V104": "VZ",     # Verizon
    "747525103": "QCOM",   # Qualcomm
    "278642103": "EBAY",   # eBay
    "70450Y103": "PYPL",   # PayPal
    "693475105": "PNC",    # PNC Financial
    "30231G102": "XOM",    # Exxon Mobil
    "11135F101": "AVGO",   # Broadcom
    "98138H101": "WDAY",   # Workday
    "084670702": "BRK.B",  # Berkshire Hathaway Cl B
    "084670108": "BRK.A",  # Berkshire Hathaway Cl A
    "674599105": "OXY",    # Occidental Petroleum
    "949746101": "WFC",    # Wells Fargo
    "902973304": "USB",    # U.S. Bancorp
    "172967424": "C",      # Citigroup
    "500754106": "KHC",    # Kraft Heinz
    "23918K108": "DVA",    # DaVita
    "501044101": "KR",     # Kroger
    "H1467J104": "CB",     # Chubb
    "01609W102": "BABA",   # Alibaba ADR
    "722304102": "PDD",    # PDD Holdings ADR
    "27579R104": "EWBC",   # East West Bancorp
    "459200101": "IBM",    # IBM
    "90353T100": "UBER",   # Uber Technologies
    "11271J107": "BN",     # Brookfield Corp
    "76131D103": "QSR",    # Restaurant Brands International
    "874039100": "TSM",    # Taiwan Semiconductor ADR
    "16119P108": "CMG",    # Chipotle Mexican Grill
}

_SUFFIX_RE = re.compile(
    r"\b(INC|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|LP|LLC|HLDGS|HOLDINGS|"
    r"GROUP|GRP|TRUST|THE|ADR|SP|SPONSORED|NEW|CLASS|CL|COM|COMMON|STK|CAP|"
    r"SER|SERIES|A|B|C)\b"
)
_NONALNUM_RE = re.compile(r"[^A-Z0-9 ]")


def _normalize_name(name: str) -> str:
    s = name.upper()
    s = _NONALNUM_RE.sub(" ", s)
    s = _SUFFIX_RE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


async def _name_to_ticker_index() -> dict[str, str]:
    async def _build() -> dict[str, str]:
        tm = await ticker_map()
        out: dict[str, str] = {}
        for row in tm.values():
            norm = _normalize_name(str(row["name"]))
            if norm and norm not in out:
                out[norm] = row["ticker"]
        return out

    return await amemoize("sec:13f:name_index:v1", _build, ttl=TTL_FILINGS)


def _localname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _latest_13f(sub: dict[str, Any]) -> dict[str, Any] | None:
    recent = sub.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    accessions = recent.get("accessionNumber", [])
    dates = recent.get("filingDate", [])
    periods = recent.get("reportDate", [])
    primary = recent.get("primaryDocument", [])
    for i, form in enumerate(forms):
        if form in ("13F-HR", "13F-HR/A"):
            return {
                "accession": accessions[i],
                "filed": dates[i] if i < len(dates) else None,
                "period": periods[i] if i < len(periods) else None,
                "form": form,
                "primary": primary[i] if i < len(primary) else None,
            }
    return None


async def _info_table_url(cik: str, accession: str) -> str | None:
    cik_int = int(cik)
    acc_nodash = accession.replace("-", "")
    index_url = f"{SEC_BASE}/Archives/edgar/data/{cik_int}/{acc_nodash}/index.json"
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(index_url, headers=_www_headers())
        r.raise_for_status()
        data = r.json()
    items = data.get("directory", {}).get("item", [])
    candidates: list[str] = []
    for it in items:
        name = str(it.get("name", ""))
        low = name.lower()
        if not low.endswith(".xml"):
            continue
        if low == "primary_doc.xml":
            continue
        # The info table is the non-primary XML; prefer obvious names first.
        if "infotable" in low or "13f" in low:
            return f"{SEC_BASE}/Archives/edgar/data/{cik_int}/{acc_nodash}/{name}"
        candidates.append(name)
    if candidates:
        return f"{SEC_BASE}/Archives/edgar/data/{cik_int}/{acc_nodash}/{candidates[0]}"
    return None


def _parse_info_table(xml_text: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text)
    holdings: list[dict[str, Any]] = []
    for el in root.iter():
        if _localname(el.tag) != "infoTable":
            continue
        rec: dict[str, Any] = {}
        for child in el.iter():
            tag = _localname(child.tag)
            text = (child.text or "").strip()
            if tag == "nameOfIssuer":
                rec["name"] = text
            elif tag == "titleOfClass":
                rec["class"] = text
            elif tag == "cusip":
                rec["cusip"] = text.upper()
            elif tag == "value" and text:
                try:
                    rec["value"] = float(text)
                except ValueError:
                    pass
            elif tag == "sshPrnamt" and text:
                try:
                    rec["shares"] = float(text)
                except ValueError:
                    pass
        if rec.get("name") and rec.get("value") is not None:
            holdings.append(rec)
    return holdings


async def _resolve_ticker(cusip: str, name: str, name_index: dict[str, str]) -> str | None:
    t = _CUSIP_TICKER.get(cusip.upper())
    if t:
        return t
    norm = _normalize_name(name)
    if norm in name_index:
        return name_index[norm]
    # Try progressively shorter prefixes of the normalized name.
    parts = norm.split()
    for n in range(len(parts) - 1, 0, -1):
        key = " ".join(parts[:n])
        if key in name_index:
            return name_index[key]
    return None


async def _build_portfolio(inv: Investor) -> dict[str, Any]:
    sub = await submissions(inv.cik)
    filing = _latest_13f(sub)
    if filing is None:
        return {
            "slug": inv.slug,
            "name": inv.name,
            "manager": inv.manager,
            "cik": inv.cik,
            "blurb": inv.blurb,
            "error": "No 13F filing found.",
            "holdings": [],
        }

    accession = filing["accession"]

    async def _fetch_parse() -> list[dict[str, Any]]:
        url = await _info_table_url(inv.cik, accession)
        if not url:
            return []
        async with httpx.AsyncClient(timeout=45) as client:
            r = await client.get(url, headers=_www_headers())
            r.raise_for_status()
            return _parse_info_table(r.text)

    raw = await amemoize(f"sec:13f:table:{accession}", _fetch_parse, ttl=TTL_FILINGS)

    # Aggregate by issuer name (combines split share-class lines).
    agg: dict[str, dict[str, Any]] = {}
    for h in raw:
        key = h.get("name", "").upper()
        bucket = agg.setdefault(
            key,
            {"name": h.get("name"), "cusip": h.get("cusip"), "value": 0.0, "shares": 0.0},
        )
        bucket["value"] += float(h.get("value") or 0.0)
        bucket["shares"] += float(h.get("shares") or 0.0)

    total = sum(b["value"] for b in agg.values()) or 1.0
    name_index = await _name_to_ticker_index()

    rows: list[dict[str, Any]] = []
    for b in agg.values():
        ticker = await _resolve_ticker(b.get("cusip") or "", b.get("name") or "", name_index)
        rows.append(
            {
                "name": b["name"],
                "ticker": ticker,
                "cusip": b.get("cusip"),
                "value": b["value"],
                "shares": b["shares"] or None,
                "weight": b["value"] / total,
            }
        )
    rows.sort(key=lambda r: r["value"], reverse=True)

    return {
        "slug": inv.slug,
        "name": inv.name,
        "manager": inv.manager,
        "cik": inv.cik,
        "blurb": inv.blurb,
        "period": filing.get("period"),
        "filed": filing.get("filed"),
        "form": filing.get("form"),
        "total_value": total,
        "holding_count": len(rows),
        "holdings": rows,
    }


async def get_portfolio(slug: str) -> dict[str, Any] | None:
    inv = INVESTOR_BY_SLUG.get(slug)
    if inv is None:
        return None
    return await amemoize(f"sec:13f:portfolio:{slug}", lambda: _build_portfolio(inv), ttl=TTL_FILINGS)


def list_investors() -> list[dict[str, Any]]:
    return [
        {
            "slug": i.slug,
            "name": i.name,
            "manager": i.manager,
            "cik": i.cik,
            "blurb": i.blurb,
        }
        for i in INVESTORS
    ]


async def get_all_portfolios() -> list[dict[str, Any]]:
    return await asyncio.gather(*(get_portfolio(i.slug) for i in INVESTORS))  # type: ignore[return-value]


def last_refreshed_at() -> int | None:
    """Epoch-ms of the last full refresh, or None if never refreshed."""
    v = cache.get(_REFRESHED_AT_KEY)
    return int(v) if isinstance(v, (int, float)) else None


async def refresh_all() -> dict[str, Any]:
    """Evict cached 13F data and rebuild every portfolio from the latest filings.

    Busts the per-investor submissions (so the newest 13F is detected) and all
    ``sec:13f:*`` keys (portfolios, parsed tables, name index), then rewarms.
    """
    import time

    for inv in INVESTORS:
        cache.delete(f"sec:submissions:{inv.cik}")
    cache.clear_prefix("sec:13f:")  # portfolios + tables + name index

    portfolios = await get_all_portfolios()
    ts = int(time.time() * 1000)
    cache.set_(_REFRESHED_AT_KEY, ts, ttl=None)
    built = sum(1 for p in portfolios if p and not p.get("error"))
    return {"refreshed_at": ts, "investors": len(INVESTORS), "rebuilt": built}
