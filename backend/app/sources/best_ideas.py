"""Best ideas: pooled highest-conviction holdings of a hand-picked set of managers.

For every manager with a public Form 13F-HR we read the two most recent
quarterly filings from EDGAR, then produce:

  * ``positions``  every (manager, stock) pair ranked by its % of that manager's
                   portfolio, highest first: the pooled conviction list.
  * ``by_stock``   the same positions grouped by stock (how many of these
                   managers own it, combined and largest weight).
  * ``moves``      NEW and ADD positions in the latest filing versus the one
                   before, ranked by their % of the manager's portfolio.

Weights are computed on long stock and bond lines only: put and call option
lines are excluded from both the holding list and the portfolio total, since a
13F reports the notional value of the underlying, not the option's cost.

Managers who don't file a 13F (too small, non-US, or not a fund at all) are
listed with the reason. Their holdings can be added by hand in
``backend/data/best_ideas_manual.json`` and are then pooled with the rest.
"""
from __future__ import annotations

import asyncio
import json
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from .. import cache
from ..cache import TTL_FILINGS, amemoize
from .sec import SEC_BASE, _www_headers, submissions
from .superinvestors import _CUSIP_TICKER, _info_table_url, _localname, _name_to_ticker_index, _resolve_ticker

MANUAL_FILE = Path(__file__).resolve().parents[2] / "data" / "best_ideas_manual.json"
_PREFIX = "best_ideas:"
_REFRESHED_AT_KEY = "best_ideas_meta:refreshed_at"
_SEC_CONCURRENCY = asyncio.Semaphore(4)  # SEC asks for <= 10 requests/second


@dataclass(frozen=True, slots=True)
class Manager:
    slug: str
    person: str
    firm: str
    group: str               # "Superinvestors" or "Fintwit & idea sites"
    cik: str | None = None   # 10-digit CIK of the 13F filer; None = no 13F
    note: str = ""           # why there is no 13F, or what the filer is


MANAGERS: list[Manager] = [
    Manager("tci", "Chris Hohn", "TCI Fund Management", "Superinvestors", "0001647251"),
    Manager("duquesne", "Stanley Druckenmiller", "Duquesne Family Office", "Superinvestors", "0001536411"),
    Manager("whale-rock", "Alex Sacerdote", "Whale Rock Capital Management", "Superinvestors", "0001387322"),
    Manager("baker-bros", "Julian & Felix Baker", "Baker Bros. Advisors", "Superinvestors", "0001263508"),
    Manager("himalaya", "Li Lu", "Himalaya Capital Management", "Superinvestors", "0001709323"),
    Manager("castle-hook", "Castle Hook Partners", "Castle Hook Partners LP", "Superinvestors", "0001687241"),
    Manager("greenlight", "David Einhorn", "DME Capital Management (Greenlight)", "Superinvestors", "0001489933",
            "Greenlight's 13F has been filed by DME Capital Management since 2024."),
    Manager("rv-capital", "Rob Vinall", "RV Capital AG", "Superinvestors", "0001766596",
            "US-listed holdings only; the 13F omits non-US listings."),
    Manager("punch-card", "Norbert Lou", "Punch Card Management", "Superinvestors", "0001631664"),
    Manager("elliott", "Paul Singer", "Elliott Investment Management", "Superinvestors", "0001791786"),
    Manager("valueact", "Mason Morfit", "ValueAct Holdings", "Superinvestors", "0001418814"),
    Manager("cassel", "Ian Cassel", "MicroCapClub / Intelligent Fanatics", "Superinvestors", None,
            "No 13F: personal account and Intelligent Fanatics are below the $100M filing threshold."),
    Manager("bilbel", "Bilbel Capital", "Bilbel Capital Fund LP", "Fintwit & idea sites", None,
            "No 13F: files only a Form D (below the $100M threshold)."),
    Manager("smoak", "Smoak Capital", "Smoak Capital Management", "Fintwit & idea sites", None,
            "No 13F: files only a Form D (below the $100M threshold)."),
    Manager("seb-krog", "Seb Krog", "", "Fintwit & idea sites", None,
            "No SEC filer found; add holdings from letters or posts by hand."),
    Manager("vic", "Value Investors Club", "valueinvestorsclub.com", "Fintwit & idea sites", None,
            "An idea-sharing site, not a fund, so there is no 13F; add recent ideas by hand."),
]
MANAGER_BY_SLUG = {m.slug: m for m in MANAGERS}


# ---- EDGAR ---------------------------------------------------------------------------------
def recent_13f_filings(sub: dict[str, Any], n: int = 2) -> list[dict[str, Any]]:
    """The latest ``n`` quarterly 13F-HR filings, one per report period, newest first.

    An original 13F-HR is preferred for each period; an amendment is used only when the
    period has no original (amendments are often partial "new holdings" add-ons).
    """
    recent = sub.get("filings", {}).get("recent", {})
    by_period: dict[str, dict[str, Any]] = {}
    for i, form in enumerate(recent.get("form", [])):
        if form not in ("13F-HR", "13F-HR/A"):
            continue
        period = recent["reportDate"][i]
        rec = {"accession": recent["accessionNumber"][i], "filed": recent["filingDate"][i],
               "period": period, "form": form}
        have = by_period.get(period)
        if have is None or (have["form"] == "13F-HR/A" and form == "13F-HR"):
            by_period[period] = rec
    return [by_period[p] for p in sorted(by_period, reverse=True)[:n]]


def parse_info_table(xml_text: str) -> list[dict[str, Any]]:
    """Info-table rows with issuer, CUSIP, value (USD), shares/principal and option flag."""
    rows = []
    for el in ET.fromstring(xml_text).iter():
        if _localname(el.tag) != "infoTable":
            continue
        rec: dict[str, Any] = {"put_call": None, "amount_type": "SH"}
        for child in el.iter():
            tag, text = _localname(child.tag), (child.text or "").strip()
            if tag == "nameOfIssuer":
                rec["name"] = text
            elif tag == "titleOfClass":
                rec["class"] = text
            elif tag == "cusip":
                rec["cusip"] = text.upper()
            elif tag == "value" and text:
                rec["value"] = float(text)
            elif tag == "sshPrnamt" and text:
                rec["amount"] = float(text)
            elif tag == "sshPrnamtType" and text:
                rec["amount_type"] = text.upper()
            elif tag == "putCall" and text:
                rec["put_call"] = text.upper()
        if rec.get("name") and rec.get("cusip") and rec.get("value") is not None:
            rows.append(rec)
    return rows


def _implied_price(rows: list[dict[str, Any]]) -> float:
    """Median reported value per share across stock lines (inf when there are none)."""
    px = sorted(float(r["value"]) / float(r["amount"]) for r in rows
                if not r.get("put_call") and r.get("amount_type", "SH") == "SH" and r.get("amount"))
    return px[len(px) // 2] if px else float("inf")


def aggregate(rows: list[dict[str, Any]], period: str | None = None) -> dict[str, dict[str, Any]]:
    """Long stock/bond positions keyed by 6-character CUSIP issuer code (merges share classes).

    13F values were reported in thousands of dollars before 2023, whole dollars since.
    """
    scale = 1000.0 if period and period < "2022-12-31" else 1.0
    if scale == 1.0 and _implied_price(rows) < 1.0:
        scale = 1000.0  # some filers (e.g. Duquesne) still report in thousands; no real book trades at < $1/share
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        if r.get("put_call"):
            continue
        key = r["cusip"][:6]
        b = out.setdefault(key, {"issuer": key, "name": r["name"], "value": 0.0, "shares": 0.0, "classes": {}})
        b["value"] += float(r["value"]) * scale
        if r.get("amount_type", "SH") == "SH":
            b["shares"] += float(r.get("amount") or 0.0)
        b["classes"][r["cusip"]] = b["classes"].get(r["cusip"], 0.0) + float(r["value"])
    total = sum(b["value"] for b in out.values())
    for b in out.values():
        b["weight"] = b["value"] / total if total else 0.0
        b["cusip"] = max(b["classes"], key=b["classes"].get)  # the largest share class names the ticker
        b["classes"] = sorted(b["classes"])
    return out


def classify(now: dict[str, Any], prev: dict[str, Any] | None) -> tuple[str, float | None]:
    """NEW / ADD / TRIM / HOLD and the % change in shares (None when not comparable)."""
    if prev is None:
        return "NEW", None
    a, b = prev.get("shares") or 0.0, now.get("shares") or 0.0
    if a <= 0 or b <= 0:  # bonds or missing share counts: compare dollar value instead
        a, b = prev.get("value") or 0.0, now.get("value") or 0.0
    if a <= 0:
        return "NEW", None
    change = b / a - 1
    if change > 0.005:
        return "ADD", change
    if change < -0.005:
        return "TRIM", change
    return "HOLD", change


async def _sec_get(url: str) -> httpx.Response:
    async with _SEC_CONCURRENCY:
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.get(url, headers=_www_headers())
            r.raise_for_status()
            await asyncio.sleep(0.12)
            return r


async def _filing_rows(cik: str, accession: str) -> list[dict[str, Any]]:
    async def fetch() -> list[dict[str, Any]]:
        async with _SEC_CONCURRENCY:
            url = await _info_table_url(cik, accession)
        if not url:
            return []
        return parse_info_table((await _sec_get(url)).text)

    # A filed accession never changes, so cache it for a long time.
    return await amemoize(f"{_PREFIX}table:{accession}", fetch, ttl=90 * 24 * 3600)


# ---- CUSIP -> ticker ------------------------------------------------------------------------
OPENFIGI = "https://api.openfigi.com/v3/mapping"
_FIGI_BATCH = 10           # jobs per request without an API key
_FIGI_PAUSE = 2.6          # seconds between requests (keyless limit: 25 per minute)
# Non-US (CINS) codes that OpenFIGI doesn't resolve, taken from the filings' issuer names.
_CINS_TICKER = {"N3168P101": "FER", "M8769Q102": "TEVA", "N62509109": "NAMS", "N20944109": "CNH",
                "G25457105": "CRDO", "G25508105": "CRH"}


def _figi_pick(data: list[dict[str, Any]]) -> str | None:
    """Prefer the US composite listing; otherwise the first equity listing."""
    if not data:
        return None
    rows = [d for d in data if d.get("marketSector") == "Equity"] or data
    us = next((d for d in rows if d.get("exchCode") == "US"), None)
    ticker = (us or rows[0]).get("ticker")
    return ticker.replace("/", ".").upper() if ticker else None


async def figi_tickers(cusips: list[str]) -> dict[str, str | None]:
    """Map CUSIPs to tickers through OpenFIGI, caching each answer (including misses)."""
    out: dict[str, str | None] = {}
    todo = []
    for c in dict.fromkeys(cusips):
        hit = cache.get(f"{_PREFIX}figi:{c}")
        if hit is not None:
            out[c] = hit or None
        else:
            todo.append(c)
    async with httpx.AsyncClient(timeout=30) as client:
        for i in range(0, len(todo), _FIGI_BATCH):
            batch = todo[i:i + _FIGI_BATCH]
            if i:
                await asyncio.sleep(_FIGI_PAUSE)
            answers = None
            for attempt in range(3):
                try:
                    r = await client.post(OPENFIGI, json=[{"idType": "ID_CUSIP", "idValue": c} for c in batch])
                    if r.status_code == 429:  # keyless limit hit: wait out the window, then retry
                        await asyncio.sleep(float(r.headers.get("ratelimit-reset") or 20) + 1)
                        continue
                    r.raise_for_status()
                    answers = r.json()
                    break
                except (httpx.HTTPError, ValueError):
                    break
            if answers is None:
                break  # leave the rest for the next refresh
            for c, ans in zip(batch, answers):
                t = _figi_pick(ans.get("data") or [])
                out[c] = t
                cache.set_(f"{_PREFIX}figi:{c}", t or "", ttl=None if t else 30 * 24 * 3600)
    return out


# ---- portfolio per manager ------------------------------------------------------------------
def _manual() -> dict[str, Any]:
    if not MANUAL_FILE.exists():
        return {}
    try:
        return json.loads(MANUAL_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _base(m: Manager) -> dict[str, Any]:
    return {"slug": m.slug, "person": m.person, "firm": m.firm, "group": m.group, "cik": m.cik, "note": m.note}


def _manual_portfolio(m: Manager, spec: dict[str, Any] | None) -> dict[str, Any]:
    if not spec or not spec.get("holdings"):
        return {**_base(m), "source": "none", "positions": []}
    positions = []
    for i, h in enumerate(sorted(spec["holdings"], key=lambda h: -float(h.get("weight") or 0)), 1):
        w = float(h.get("weight") or 0)
        positions.append({"ticker": (h.get("ticker") or "").upper() or None, "name": h.get("name") or h.get("ticker"),
                          "issuer": (h.get("ticker") or h.get("name") or "").upper(), "value": None, "shares": None,
                          "weight": w / 100 if w > 1 else w, "rank": i, "status": (h.get("status") or "").upper() or None,
                          "share_change": None, "prev_weight": None})
    return {**_base(m), "source": "manual", "period": spec.get("as_of"), "source_note": spec.get("source"),
            "holding_count": len(positions), "positions": positions}


async def _portfolio(m: Manager) -> dict[str, Any]:
    if not m.cik:
        return _manual_portfolio(m, _manual().get(m.slug))
    try:
        filings = recent_13f_filings(await submissions(m.cik))
        if not filings:
            return {**_base(m), "source": "13F", "error": "No 13F-HR filings found.", "positions": []}
        latest = filings[0]
        prior = filings[1] if len(filings) > 1 else None
        tables = await asyncio.gather(*(_filing_rows(m.cik, f["accession"]) for f in filings))
        now = aggregate(tables[0], latest["period"])
        before = aggregate(tables[1], prior["period"]) if prior else {}
    except (httpx.HTTPError, ET.ParseError) as exc:
        return {**_base(m), "source": "13F", "error": f"EDGAR fetch failed: {exc}", "positions": []}

    name_index = await _name_to_ticker_index()
    figi = await figi_tickers([b["cusip"] for b in now.values() if b["cusip"] not in _CUSIP_TICKER])
    positions = []
    for rank, b in enumerate(sorted(now.values(), key=lambda b: -b["value"]), 1):
        p = before.get(b["issuer"])
        status, change = classify(b, p) if prior else (None, None)
        ticker = _CUSIP_TICKER.get(b["cusip"]) or _CINS_TICKER.get(b["cusip"]) or figi.get(b["cusip"]) or await _resolve_ticker(b["cusip"], b["name"], name_index)
        positions.append({
            "ticker": ticker,
            "name": b["name"], "issuer": b["issuer"], "cusip": b["cusip"],
            "value": b["value"], "shares": b["shares"] or None, "weight": b["weight"], "rank": rank,
            "status": status, "share_change": change, "prev_weight": p["weight"] if p else None,
        })
    sold = [{"name": p["name"], "issuer": k, "prev_weight": p["weight"]}
            for k, p in before.items() if k not in now]
    return {
        **_base(m), "source": "13F", "period": latest["period"], "filed": latest["filed"],
        "accession": latest["accession"], "prior_period": prior["period"] if prior else None,
        "total_value": sum(b["value"] for b in now.values()), "holding_count": len(positions),
        "positions": positions, "sold_out": sorted(sold, key=lambda s: -s["prev_weight"]),
    }


async def get_portfolio(slug: str) -> dict[str, Any] | None:
    m = MANAGER_BY_SLUG.get(slug)
    if m is None:
        return None
    if not m.cik:  # manual holdings: read fresh so edits to the JSON show immediately
        return await _portfolio(m)
    key = f"{_PREFIX}portfolio:{slug}"
    hit = cache.get(key)
    if hit is not None:
        return hit
    out = await _portfolio(m)
    if not out.get("error"):  # don't pin a transient EDGAR failure for hours
        cache.set_(key, out, ttl=TTL_FILINGS)
    return out


# ---- pooled views ---------------------------------------------------------------------------
def pool(portfolios: list[dict[str, Any]]) -> dict[str, Any]:
    positions, stocks = [], {}
    for p in portfolios:
        for pos in p.get("positions", []):
            row = {**pos, "manager": p["slug"], "person": p["person"], "firm": p["firm"],
                   "period": p.get("period"), "source": p.get("source")}
            positions.append(row)
            key = pos["issuer"] or pos["ticker"]  # CUSIP issuer code merges share classes across managers
            s = stocks.setdefault(key, {"ticker": pos["ticker"], "name": pos["name"], "holders": [],
                                        "total_weight": 0.0, "max_weight": 0.0, "total_value": 0.0})
            s["holders"].append({"manager": p["slug"], "person": p["person"], "weight": pos["weight"],
                                 "status": pos.get("status")})
            s["total_weight"] += pos["weight"]
            s["max_weight"] = max(s["max_weight"], pos["weight"])
            s["total_value"] += pos.get("value") or 0.0
    positions.sort(key=lambda r: -r["weight"])
    by_stock = sorted(stocks.values(), key=lambda s: (-s["total_weight"], -s["max_weight"]))
    for s in by_stock:
        s["holders"].sort(key=lambda h: -h["weight"])
        s["holder_count"] = len(s["holders"])
    moves = [r for r in positions if r.get("status") in ("NEW", "ADD")]
    return {"positions": positions, "by_stock": by_stock, "moves": moves}


async def best_ideas() -> dict[str, Any]:
    portfolios = await asyncio.gather(*(get_portfolio(m.slug) for m in MANAGERS))
    managers = [{k: v for k, v in p.items() if k not in ("positions", "sold_out")}
                | {"position_count": len(p.get("positions", []))} for p in portfolios]
    return {"managers": managers, **pool(portfolios), "refreshed_at": cache.get(_REFRESHED_AT_KEY),
            "manual_file": str(MANUAL_FILE)}


async def refresh() -> dict[str, Any]:
    """Re-check EDGAR for new filings and rebuild every portfolio (filed tables stay cached)."""
    for m in MANAGERS:
        if m.cik:
            cache.delete(f"sec:submissions:{m.cik}")
    cache.clear_prefix(f"{_PREFIX}portfolio:")
    out = await best_ideas()
    ts = int(time.time() * 1000)
    cache.set_(_REFRESHED_AT_KEY, ts, ttl=None)
    out["refreshed_at"] = ts
    return out
