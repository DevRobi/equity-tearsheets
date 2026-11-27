"""SEC EDGAR client.

Primary source of truth for fundamentals (income statement, balance sheet,
cash flow). SEC EDGAR exposes a free JSON API with structured XBRL facts that
issuers file in 10-K/10-Q documents. We normalize those XBRL "concepts" into
a canonical statement shape the rest of the app can consume.

Key endpoints used:
  * https://www.sec.gov/files/company_tickers.json
      - Ticker -> CIK + company name mapping (all registrants).
  * https://data.sec.gov/submissions/CIK{cik}.json
      - Filing metadata, SIC code, addresses, exchange.
  * https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json
      - All numeric XBRL facts ever reported by the issuer.

Notes on mapping: different filers use different tags for semantically equal
concepts (e.g. Revenue vs. RevenueFromContractWithCustomerExcludingAssessedTax
vs. SalesRevenueNet). We try a ranked list of candidates per canonical field
and pick the first with data.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Iterable

import httpx

from ..cache import TTL_FILINGS, TTL_SEARCH, amemoize
from ..config import settings

SEC_BASE = "https://www.sec.gov"
SEC_DATA = "https://data.sec.gov"


def _headers() -> dict[str, str]:
    return {
        "User-Agent": settings.sec_user_agent,
        "Accept-Encoding": "gzip, deflate",
        "Host": "data.sec.gov",
    }


def _www_headers() -> dict[str, str]:
    return {
        "User-Agent": settings.sec_user_agent,
        "Accept-Encoding": "gzip, deflate",
        "Host": "www.sec.gov",
    }


# ---------------------------------------------------------------------------
# Ticker <-> CIK mapping
# ---------------------------------------------------------------------------


async def _fetch_ticker_map() -> dict[str, dict[str, Any]]:
    url = f"{SEC_BASE}/files/company_tickers.json"
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(url, headers=_www_headers())
        r.raise_for_status()
        data = r.json()
    out: dict[str, dict[str, Any]] = {}
    for _, row in data.items():
        ticker = str(row["ticker"]).upper()
        out[ticker] = {
            "cik": int(row["cik_str"]),
            "cik_str": f"{int(row['cik_str']):010d}",
            "ticker": ticker,
            "name": row["title"],
        }
    return out


async def ticker_map() -> dict[str, dict[str, Any]]:
    return await amemoize(
        "sec:ticker_map:v1",
        _fetch_ticker_map,
        ttl=TTL_SEARCH,
    )


async def resolve_ticker(ticker: str) -> dict[str, Any] | None:
    tm = await ticker_map()
    return tm.get(ticker.upper())


async def search_tickers(query: str, limit: int = 10) -> list[dict[str, Any]]:
    if not query:
        return []
    q = query.upper().strip()
    tm = await ticker_map()
    starts: list[dict[str, Any]] = []
    contains: list[dict[str, Any]] = []
    for row in tm.values():
        if row["ticker"] == q:
            return [row] + [
                r for r in tm.values()
                if r["ticker"] != q and (r["ticker"].startswith(q) or q in r["name"].upper())
            ][: limit - 1]
        if row["ticker"].startswith(q):
            starts.append(row)
        elif q in row["ticker"] or q in row["name"].upper():
            contains.append(row)
    return (starts + contains)[:limit]


# ---------------------------------------------------------------------------
# Submissions (metadata)
# ---------------------------------------------------------------------------


async def submissions(cik: str) -> dict[str, Any]:
    async def _fetch() -> dict[str, Any]:
        url = f"{SEC_DATA}/submissions/CIK{cik}.json"
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(url, headers=_headers())
            r.raise_for_status()
            return r.json()

    return await amemoize(f"sec:submissions:{cik}", _fetch, ttl=TTL_FILINGS)


# ---------------------------------------------------------------------------
# Company facts (XBRL)
# ---------------------------------------------------------------------------


async def company_facts(cik: str) -> dict[str, Any]:
    async def _fetch() -> dict[str, Any]:
        url = f"{SEC_DATA}/api/xbrl/companyfacts/CIK{cik}.json"
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.get(url, headers=_headers())
            r.raise_for_status()
            return r.json()

    return await amemoize(f"sec:facts:{cik}", _fetch, ttl=TTL_FILINGS)


# ---------------------------------------------------------------------------
# Concept normalization
# ---------------------------------------------------------------------------

# Canonical name -> ranked list of XBRL concept candidates (us-gaap first,
# then ifrs-full fall-backs where applicable).
CANONICAL_CONCEPTS: dict[str, list[str]] = {
    # Income statement
    "revenue": [
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
    ],
    "cost_of_revenue": [
        "CostOfRevenue",
        "CostOfGoodsAndServicesSold",
        "CostOfGoodsSold",
    ],
    "gross_profit": ["GrossProfit"],
    "rnd": [
        "ResearchAndDevelopmentExpense",
        "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",
    ],
    "sga": [
        "SellingGeneralAndAdministrativeExpense",
        "GeneralAndAdministrativeExpense",
    ],
    "operating_income": [
        "OperatingIncomeLoss",
    ],
    "interest_expense": [
        "InterestExpense",
        "InterestExpenseDebt",
    ],
    "tax_expense": [
        "IncomeTaxExpenseBenefit",
    ],
    "pretax_income": [
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ],
    "net_income": [
        "NetIncomeLoss",
        "ProfitLoss",
    ],
    "eps_diluted": [
        "EarningsPerShareDiluted",
        "IncomeLossFromContinuingOperationsPerDilutedShare",
    ],
    "eps_basic": ["EarningsPerShareBasic"],
    "shares_diluted": [
        "WeightedAverageNumberOfDilutedSharesOutstanding",
    ],
    "shares_basic": [
        "WeightedAverageNumberOfSharesOutstandingBasic",
    ],
    "shares_outstanding": [
        "CommonStockSharesOutstanding",
        "EntityCommonStockSharesOutstanding",
    ],
    "da": [
        "DepreciationDepletionAndAmortization",
        "DepreciationAndAmortization",
        "Depreciation",
    ],

    # Balance sheet
    "assets": ["Assets"],
    "assets_current": ["AssetsCurrent"],
    "liabilities": ["Liabilities"],
    "liabilities_current": ["LiabilitiesCurrent"],
    "liabilities_noncurrent": ["LiabilitiesNoncurrent"],
    "equity": [
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    ],
    "cash": [
        "CashAndCashEquivalentsAtCarryingValue",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
        "Cash",
    ],
    "short_term_investments": [
        "ShortTermInvestments",
        "MarketableSecuritiesCurrent",
        "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
    ],
    "long_term_investments": [
        "LongTermInvestments",
        "MarketableSecuritiesNoncurrent",
    ],
    "inventory": ["InventoryNet"],
    "receivables": [
        "AccountsReceivableNetCurrent",
        "ReceivablesNetCurrent",
    ],
    "accounts_payable": [
        "AccountsPayableCurrent",
        "AccountsPayableAndAccruedLiabilitiesCurrent",
    ],
    "goodwill": ["Goodwill"],
    "intangibles": [
        "IntangibleAssetsNetExcludingGoodwill",
        "FiniteLivedIntangibleAssetsNet",
    ],
    "ppe": [
        "PropertyPlantAndEquipmentNet",
    ],
    "retained_earnings": [
        "RetainedEarningsAccumulatedDeficit",
        "RetainedEarningsUnappropriated",
    ],
    "short_term_debt": [
        "ShortTermBorrowings",
        "LongTermDebtCurrent",
        "DebtCurrent",
        "CommercialPaper",
    ],
    "long_term_debt": [
        "LongTermDebtNoncurrent",
        "LongTermDebt",
    ],
    "total_debt": [
        "DebtLongtermAndShorttermCombinedAmount",
    ],
    "operating_lease_liability": [
        "OperatingLeaseLiability",
    ],

    # Cash flow
    "cfo": [
        "NetCashProvidedByUsedInOperatingActivities",
    ],
    "cfi": [
        "NetCashProvidedByUsedInInvestingActivities",
    ],
    "cff": [
        "NetCashProvidedByUsedInFinancingActivities",
    ],
    "capex": [
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
        "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets",
        "PaymentsToAcquirePropertyPlantAndEquipmentSoftwareAndOtherIntangibleAssets",
        "CapitalExpenditures",
    ],
    "sbc": [
        "ShareBasedCompensation",
        "StockBasedCompensation",
    ],
    "dividends_paid": [
        "PaymentsOfDividendsCommonStock",
        "PaymentsOfDividends",
    ],
    "buybacks": [
        "PaymentsForRepurchaseOfCommonStock",
        "PaymentsForRepurchaseOfEquity",
    ],
    "dps": [
        "CommonStockDividendsPerShareDeclared",
        "CommonStockDividendsPerShareCashPaid",
    ],
}


def _merged_concept(facts: dict[str, Any], keys: Iterable[str]) -> dict[str, Any] | None:
    """Return a synthetic concept block whose units arrays are the union of
    all matching candidate concepts.

    Issuers often change the XBRL tag they use for the same economic concept
    over time (e.g. NVDA reported capex as `PaymentsToAcquirePropertyPlant-
    AndEquipment` through 2012 then switched to `PaymentsToAcquireProductive-
    Assets`).  Merging all candidate tags and deduping by `(end, form)` picks
    up whichever series is current without losing history."""
    us_gaap = facts.get("facts", {}).get("us-gaap", {})
    ifrs = facts.get("facts", {}).get("ifrs-full", {})
    dei = facts.get("facts", {}).get("dei", {})
    merged_units: dict[str, list[dict[str, Any]]] = {}
    seen: set[tuple[str, str, str, str]] = set()
    found = False
    for ns in (us_gaap, ifrs, dei):
        for k in keys:
            concept = ns.get(k)
            if not concept:
                continue
            found = True
            for unit, rows in concept.get("units", {}).items():
                bucket = merged_units.setdefault(unit, [])
                for r in rows:
                    key = (
                        str(r.get("end", "")),
                        str(r.get("start", "")),
                        str(r.get("fp", "")),
                        str(r.get("form", "")),
                    )
                    if key in seen:
                        continue
                    seen.add(key)
                    bucket.append(r)
    if not found:
        return None
    return {"units": merged_units}


def _first_fact(facts: dict[str, Any], keys: Iterable[str]) -> dict[str, Any] | None:
    """Kept for back-compat: now delegates to _merged_concept."""
    return _merged_concept(facts, keys)


@dataclass(slots=True)
class Fact:
    value: float
    end: str           # period end (YYYY-MM-DD)
    fy: int | None
    fp: str | None     # FY / Q1..Q4
    form: str | None   # 10-K / 10-Q / etc.
    filed: str | None
    start: str | None = None


def _best_unit(concept: dict[str, Any]) -> list[dict[str, Any]]:
    """Pick the most relevant unit series (prefers USD, else first numeric)."""
    units = concept.get("units", {})
    if not units:
        return []
    if "USD" in units:
        return units["USD"]
    if "USD/shares" in units:
        return units["USD/shares"]
    if "shares" in units:
        return units["shares"]
    return next(iter(units.values()))


def _fy_from_sec_row(row: dict[str, Any], end: str) -> int:
    """Prefer SEC's ``fy`` (fiscal year of the period); fall back to calendar year of ``end``.

    Calendar year from ``end`` alone is wrong for off-calendar fiscal years (e.g. NVIDIA
    FY2026 Q3 ends Oct 2025 — SEC ``fy`` is 2026, ``end`` year is 2025).
    """
    raw = row.get("fy")
    if raw is not None:
        try:
            return int(raw)
        except (TypeError, ValueError):
            pass
    try:
        return int(str(end)[:4])
    except Exception:
        return 0


def _extract_annual(concept: dict[str, Any]) -> list[Fact]:
    """Pull annual observations, keyed by period `end` date.

    The SEC XBRL `fy` field isn't a reliable unique key: the same fiscal
    period is re-disclosed as a comparative in subsequent 10-Ks, sometimes
    tagged with the filing's `fy`.  Keying by `end` (the period close date)
    uniquely identifies the fiscal period, and we take the latest-filed
    value for that period (to pick up restatements)."""
    rows = _best_unit(concept)
    out: dict[str, Fact] = {}
    for r in rows:
        form = r.get("form", "")
        fp = r.get("fp")
        if fp != "FY":
            continue
        if not (
            form.startswith("10-K")
            or form.startswith("20-F")
            or form.startswith("40-F")
        ):
            continue
        end = str(r.get("end", ""))
        if not end:
            continue
        fact = Fact(
            value=float(r.get("val", 0.0)),
            end=end,
            fy=_fy_from_sec_row(r, end),
            fp=fp,
            form=form,
            filed=r.get("filed"),
            start=r.get("start"),
        )
        prev = out.get(end)
        if prev is None or (fact.filed and prev.filed and fact.filed > prev.filed):
            out[end] = fact
    return sorted(out.values(), key=lambda f: f.end)


def _extract_quarterly(concept: dict[str, Any]) -> list[Fact]:
    """Extract quarterly observations, keyed by period `end` date (see
    _extract_annual for why)."""
    rows = _best_unit(concept)
    out: dict[str, Fact] = {}
    for r in rows:
        form = r.get("form", "")
        fp = r.get("fp")
        if fp not in ("Q1", "Q2", "Q3", "Q4"):
            continue
        if not form.startswith("10-Q") and not form.startswith("10-K"):
            continue
        end = str(r.get("end", ""))
        if not end:
            continue
        fact = Fact(
            value=float(r.get("val", 0.0)),
            end=end,
            fy=_fy_from_sec_row(r, end),
            fp=fp,
            form=form,
            filed=r.get("filed"),
            start=r.get("start"),
        )
        prev = out.get(end)
        if prev is None or (fact.filed and prev.filed and fact.filed > prev.filed):
            out[end] = fact
    return sorted(out.values(), key=lambda f: f.end)


def _extract_point_in_time(concept: dict[str, Any], limit: int = 40) -> list[Fact]:
    """For instant (point-in-time) facts like shares outstanding, return the
    most recent values across all forms."""
    rows = _best_unit(concept)
    by_end: dict[str, Fact] = {}
    for r in rows:
        end = str(r.get("end", ""))
        fact = Fact(
            value=float(r.get("val", 0.0)),
            end=end,
            fy=r.get("fy"),
            fp=r.get("fp"),
            form=r.get("form"),
            filed=r.get("filed"),
            start=r.get("start"),
        )
        prev = by_end.get(end)
        if prev is None or (fact.filed and prev.filed and fact.filed > prev.filed):
            by_end[end] = fact
    return sorted(by_end.values(), key=lambda f: f.end)[-limit:]


@dataclass(slots=True)
class NormalizedFacts:
    annual: dict[str, list[Fact]]            # canonical -> list of Fact sorted by fy
    quarterly: dict[str, list[Fact]]         # canonical -> list of Fact sorted by (fy, fp)
    point_in_time: dict[str, list[Fact]]     # canonical -> list of Fact sorted by end
    # ISO currency the filer reports monetary facts in (e.g. "USD", "TWD" for a
    # 20-F filer). None when it could not be determined.
    reporting_currency: str | None = None


def _looks_like_split_ratio(ratio: float, tol: float = 0.05) -> float | None:
    """If `ratio` is within `tol` (relative) of a clean split ratio, return
    that clean ratio. Otherwise None.

    Forward splits produce ratios like 2.0, 3.0, 4.0, 5.0, 7.0, 10.0, 3/2,
    5/2, 4/3. Reverse splits produce the reciprocals.
    """
    candidates: set[float] = set()
    for n in (2, 3, 4, 5, 6, 7, 8, 10, 15, 20):
        candidates.add(float(n))
        candidates.add(1.0 / n)
    for n, d in ((3, 2), (5, 2), (5, 3), (4, 3), (7, 3), (7, 5)):
        candidates.add(n / d)
        candidates.add(d / n)
    for c in candidates:
        if abs(ratio - c) / c <= tol:
            return c
    return None


def _split_adjust_shares(series: list[Fact]) -> list[Fact]:
    """Back-adjust a share-count series for detected stock splits.

    Issuers restate comparative years for splits in the current 10-K, but
    periods that have dropped out of the 3-year comparative window stay
    on their pre-split basis.  We detect jumps whose ratio is close to a
    clean split ratio (e.g. 4.0, 10.0) and rescale older observations.

    EPS / DPS are NOT adjusted here.  Downstream callers compute per-share
    metrics from dollars / adjusted shares, which gives a consistent series.
    """
    if len(series) < 2:
        return series
    cumulative = 1.0
    adjusted: list[Fact] = [series[-1]]
    for i in range(len(series) - 2, -1, -1):
        later = series[i + 1].value
        earlier = series[i].value
        ratio = None
        if earlier > 0:
            ratio = later / earlier
        if ratio is not None:
            clean = _looks_like_split_ratio(ratio)
            if clean is not None and (clean >= 1.5 or clean <= 0.67):
                cumulative *= clean
        adj_val = earlier * cumulative
        f = series[i]
        adjusted.append(Fact(
            value=adj_val,
            end=f.end,
            fy=f.fy,
            fp=f.fp,
            form=f.form,
            filed=f.filed,
            start=f.start,
        ))
    adjusted.reverse()
    return adjusted


def normalize_facts(facts: dict[str, Any]) -> NormalizedFacts:
    annual: dict[str, list[Fact]] = {}
    quarterly: dict[str, list[Fact]] = {}
    point_in_time: dict[str, list[Fact]] = {}
    for canonical, keys in CANONICAL_CONCEPTS.items():
        concept = _first_fact(facts, keys)
        if not concept:
            continue
        ann = _extract_annual(concept)
        if ann:
            annual[canonical] = ann
        qtr = _extract_quarterly(concept)
        if qtr:
            quarterly[canonical] = qtr
        if canonical in ("shares_outstanding",):
            pit = _extract_point_in_time(concept)
            if pit:
                point_in_time[canonical] = pit

    for key in ("shares_diluted", "shares_basic"):
        if key in annual:
            annual[key] = _split_adjust_shares(annual[key])
        if key in quarterly:
            quarterly[key] = _split_adjust_shares(quarterly[key])

    return NormalizedFacts(
        annual=annual,
        quarterly=quarterly,
        point_in_time=point_in_time,
        reporting_currency=reporting_currency(facts),
    )


# Concepts whose unit reliably reveals the reporting currency.
_CURRENCY_PROBE_CONCEPTS = (
    ("us-gaap", "Assets"),
    ("us-gaap", "Revenues"),
    ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
    ("us-gaap", "NetIncomeLoss"),
    ("ifrs-full", "Assets"),
    ("ifrs-full", "Revenue"),
    ("ifrs-full", "ProfitLoss"),
)


def reporting_currency(facts: dict[str, Any] | None) -> str | None:
    """Best guess of the filer's reporting currency from companyfacts units.

    XBRL monetary units are ISO-4217 codes ("USD", "TWD", "EUR"). Foreign
    private issuers filing 20-F/40-F usually report in their home currency,
    which must not be divided into a USD share price. Returns the most common
    3-letter unit across a few anchor concepts, or None.
    """
    if not facts:
        return None
    root = facts.get("facts") or {}
    counts: dict[str, int] = {}
    for taxonomy, concept in _CURRENCY_PROBE_CONCEPTS:
        units = ((root.get(taxonomy) or {}).get(concept) or {}).get("units") or {}
        for unit, rows in units.items():
            if len(unit) == 3 and unit.isalpha() and unit.isupper():
                counts[unit] = counts.get(unit, 0) + len(rows or [])
    if not counts:
        return None
    return max(counts.items(), key=lambda kv: kv[1])[0]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def latest_annual_value(nf: NormalizedFacts, canonical: str) -> float | None:
    rows = nf.annual.get(canonical)
    if not rows:
        return None
    return rows[-1].value


def ttm_value(nf: NormalizedFacts, canonical: str) -> float | None:
    """Approximate trailing-twelve-month sum from quarterly flows.

    Only meaningful for flow (per-period) concepts, not instant (balance sheet)
    or per-share concepts."""
    rows = nf.quarterly.get(canonical)
    if not rows or len(rows) < 4:
        return None
    last4 = rows[-4:]
    return sum(r.value for r in last4)


def most_recent_balance(nf: NormalizedFacts, canonical: str) -> Fact | None:
    """Latest observation, preferring quarterly 10-Q over annual 10-K."""
    qtr = nf.quarterly.get(canonical)
    ann = nf.annual.get(canonical)
    if qtr and ann:
        return qtr[-1] if qtr[-1].end >= ann[-1].end else ann[-1]
    if qtr:
        return qtr[-1]
    if ann:
        return ann[-1]
    return None


def _fact_for_period_end(rows: list[Fact] | None, end: str) -> Fact | None:
    if not rows:
        return None
    for f in reversed(rows):
        if f.end == end:
            return f
    return None


def _sum_liabilities_current_and_noncurrent(nf: NormalizedFacts, end: str) -> float | None:
    """LiabilitiesCurrent + LiabilitiesNoncurrent for balance-sheet instant *end*."""
    lc_q = nf.quarterly.get("liabilities_current")
    lnc_q = nf.quarterly.get("liabilities_noncurrent")
    lc = _fact_for_period_end(lc_q, end)
    lnc = _fact_for_period_end(lnc_q, end)
    if lc is None or lnc is None:
        lc = _fact_for_period_end(nf.annual.get("liabilities_current"), end)
        lnc = _fact_for_period_end(nf.annual.get("liabilities_noncurrent"), end)
    if lc is None or lnc is None:
        return None
    return lc.value + lnc.value


def most_recent_total_liabilities(nf: NormalizedFacts) -> float | None:
    """Consolidated total liabilities for the latest balance sheet.

    For the same period-end as ``AssetsCurrent`` (when available): use parent
    ``Liabilities`` if the filer reported it for that instant; otherwise use
    ``LiabilitiesCurrent`` + ``LiabilitiesNoncurrent``. That way a stale parent
    ``Liabilities`` observation from an unrelated old period is never applied
    to the current balance sheet.

    If current assets are missing, fall back to the latest parent ``Liabilities``
    observation, then to the latest quarter where both components sum.
    """
    ca = most_recent_balance(nf, "assets_current")
    ref_end = ca.end if ca else None

    def parent_for_end(end: str) -> Fact | None:
        p = _fact_for_period_end(nf.quarterly.get("liabilities"), end)
        if p is not None:
            return p
        return _fact_for_period_end(nf.annual.get("liabilities"), end)

    if ref_end:
        parent_at = parent_for_end(ref_end)
        if parent_at is not None:
            return parent_at.value
        syn = _sum_liabilities_current_and_noncurrent(nf, ref_end)
        if syn is not None:
            return syn

    parent = most_recent_balance(nf, "liabilities")
    if parent:
        return parent.value

    for rows in (nf.quarterly.get("liabilities_current"), nf.annual.get("liabilities_current")):
        if not rows:
            continue
        for f in reversed(rows):
            syn = _sum_liabilities_current_and_noncurrent(nf, f.end)
            if syn is not None:
                return syn

    # Last resort: many large filers (e.g. KO) never tag a parent ``Liabilities``
    # or a clean current/noncurrent split — only ``LiabilitiesAndStockholdersEquity``.
    # Total liabilities is then total assets minus total equity at the same end.
    assets_fact = most_recent_balance(nf, "assets")
    if assets_fact is not None:
        equity_fact = _fact_for_period_end(
            nf.quarterly.get("equity"), assets_fact.end
        ) or _fact_for_period_end(nf.annual.get("equity"), assets_fact.end)
        if equity_fact is not None:
            return assets_fact.value - equity_fact.value

    return None
