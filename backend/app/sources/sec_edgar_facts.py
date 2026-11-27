"""EdgarTools-backed SEC facts adapter.

The primary source is EdgarTools' normalized Company Facts statements:
``Company.income_statement()``, ``balance_sheet()``, and
``cashflow_statement()``. They select consolidated contexts, provide long
annual history, and reconstruct discrete quarters. Standardized concept calls
remain as coverage fallbacks for common rows omitted from a statement.

Insurers normally do not file ``GrossProfit`` or ``CostOfRevenue``. When an
insurance claims row is present, gross profit is derived as operating income
plus SG&A plus operating impairment. That is equivalent to revenue less claims
and policy acquisition costs while leaving SG&A below gross profit.
"""
from __future__ import annotations

import logging
import re
import threading
import warnings
from typing import Any

from ..config import settings
from .sec import Fact, NormalizedFacts, _split_adjust_shares

log = logging.getLogger("valueline.sec_edgar")

for _name in ("edgar", "edgar.entity", "edgar.xbrl", "edgar.financials"):
    logging.getLogger(_name).setLevel(logging.ERROR)

warnings.filterwarnings(
    "ignore",
    message=r"No fact found for concept",
    category=UserWarning,
)

_identity_set = False
_identity_lock = threading.Lock()
_universe_cache: tuple[list[str], dict[str, str]] | None = None
_universe_lock = threading.Lock()


def sec_universe() -> tuple[list[str], dict[str, str]]:
    """Return SEC tickers and their listing exchanges."""
    global _universe_cache
    if _universe_cache is not None:
        return _universe_cache
    with _universe_lock:
        if _universe_cache is not None:
            return _universe_cache
        _ensure_identity()
        from edgar.reference.tickers import get_company_tickers

        df = get_company_tickers()
        tickers: list[str] = []
        exchange: dict[str, str] = {}
        for _, row in df.iterrows():
            ticker = str(row.get("ticker") or "").upper().strip()
            if not ticker:
                continue
            tickers.append(ticker)
            listed = row.get("exchange")
            if listed and str(listed).strip():
                exchange[ticker] = str(listed).strip()
        _universe_cache = (sorted(set(tickers)), exchange)
        return _universe_cache


def exchange_for(ticker: str) -> str | None:
    if _universe_cache is None:
        return None
    return _universe_cache[1].get(ticker.upper().strip())


def _ensure_identity() -> None:
    global _identity_set
    if _identity_set:
        return
    with _identity_lock:
        if _identity_set:
            return
        import edgar

        edgar.set_identity(settings.sec_user_agent)
        _identity_set = True


# Standardized Company Facts names used only when a normalized statement does
# not expose a common row.
_FLOW_CONCEPTS: dict[str, str] = {
    "revenue": "revenue",
    "cost_of_revenue": "cost_of_revenue",
    "gross_profit": "gross_profit",
    "operating_income": "operating_income",
    "net_income": "net_income",
    "pretax_income": "income_before_tax",
    "tax_expense": "income_tax_expense",
    "interest_expense": "interest_expense",
    "rnd": "research_and_development",
    "sga": "sga_expense",
    "da": "depreciation_and_amortization",
    "cfo": "operating_cash_flow",
    "cfi": "investing_cash_flow",
    "cff": "financing_cash_flow",
    "capex": "capex",
    "buybacks": "share_repurchases",
    "dividends_paid": "dividends_paid",
    "sbc": "",
}

_EPS_CONCEPTS: dict[str, str] = {
    "eps_basic": "earnings_per_share_basic",
    "eps_diluted": "earnings_per_share_diluted",
}

_INSTANT_CONCEPTS: dict[str, str] = {
    "assets": "total_assets",
    "assets_current": "total_current_assets",
    "equity": "stockholders_equity",
    "cash": "cash_and_equivalents",
    "short_term_investments": "short_term_investments",
    "long_term_investments": "long_term_investments",
    "receivables": "accounts_receivable",
    "inventory": "inventory",
    "ppe": "property_plant_equipment",
    "goodwill": "goodwill",
    "intangibles": "intangible_assets",
    "accounts_payable": "accounts_payable",
    "liabilities": "total_liabilities",
    "liabilities_current": "total_current_liabilities",
    "short_term_debt": "short_term_debt",
    "long_term_debt": "long_term_debt",
    "retained_earnings": "retained_earnings",
    "operating_lease_liability": "operating_lease_liability",
}

# Statement aliases identify rows after EdgarTools has normalized periods and
# consolidated contexts. Candidate order is significant.
_INCOME_ROWS: dict[str, tuple[str, ...]] = {
    "revenue": (
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueNet",
    ),
    "cost_of_revenue": (
        "CostOfRevenue",
        "CostOfGoodsAndServicesSold",
        "CostOfGoodsSold",
        "CostOfSales",
    ),
    "gross_profit": ("GrossProfit", "GrossProfit_Calculated"),
    "rnd": (
        "ResearchAndDevelopmentExpense",
        "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",
    ),
    "sga": (
        "SellingGeneralAndAdministrativeExpense",
        "GeneralAndAdministrativeExpense",
    ),
    "operating_income": ("OperatingIncomeLoss",),
    "interest_expense": (
        "InterestExpenseNonoperating",
        "InterestExpense",
        "InterestExpenseDebt",
    ),
    "tax_expense": ("IncomeTaxExpenseBenefit",),
    "pretax_income": (
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ),
    "net_income": ("NetIncomeLoss", "ProfitLoss"),
    "eps_diluted": (
        "EarningsPerShareDiluted",
        "IncomeLossFromContinuingOperationsPerDilutedShare",
    ),
    "eps_basic": ("EarningsPerShareBasic",),
    "shares_diluted": ("WeightedAverageNumberOfDilutedSharesOutstanding",),
    "shares_basic": ("WeightedAverageNumberOfSharesOutstandingBasic",),
    "_insurance_claims": (
        "PolicyholderBenefitsAndClaimsIncurredNet",
        "LiabilityForUnpaidClaimsAndClaimsAdjustmentExpenseIncurredClaims1",
    ),
}

_BALANCE_ROWS: dict[str, tuple[str, ...]] = {
    "assets": ("Assets",),
    "assets_current": ("AssetsCurrent",),
    "equity": (
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    ),
    "cash": (
        "CashAndCashEquivalentsAtCarryingValue",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
        "Cash",
    ),
    "short_term_investments": (
        "ShortTermInvestments",
        "MarketableSecuritiesCurrent",
        "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
    ),
    "long_term_investments": ("LongTermInvestments", "MarketableSecuritiesNoncurrent"),
    "receivables": ("AccountsReceivableNetCurrent", "ReceivablesNetCurrent"),
    "inventory": ("InventoryNet",),
    "ppe": ("PropertyPlantAndEquipmentNet",),
    "goodwill": ("Goodwill",),
    "intangibles": (
        "IntangibleAssetsNetExcludingGoodwill",
        "FiniteLivedIntangibleAssetsNet",
    ),
    "accounts_payable": (
        "AccountsPayableCurrent",
        "AccountsPayableAndAccruedLiabilitiesCurrent",
    ),
    "liabilities": ("Liabilities",),
    "liabilities_current": ("LiabilitiesCurrent",),
    "short_term_debt": (
        "ShortTermBorrowings",
        "LongTermDebtCurrent",
        "DebtCurrent",
        "CommercialPaper",
    ),
    "long_term_debt": ("LongTermDebtNoncurrent", "LongTermDebt"),
    "retained_earnings": (
        "RetainedEarningsAccumulatedDeficit",
        "RetainedEarningsUnappropriated",
    ),
    "operating_lease_liability": ("OperatingLeaseLiability",),
}

_CASH_FLOW_ROWS: dict[str, tuple[str, ...]] = {
    "cfo": ("NetCashProvidedByUsedInOperatingActivities",),
    "cfi": ("NetCashProvidedByUsedInInvestingActivities",),
    "cff": ("NetCashProvidedByUsedInFinancingActivities",),
    "capex": (
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
        "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets",
        "PaymentsToAcquirePropertyPlantAndEquipmentSoftwareAndOtherIntangibleAssets",
    ),
    "sbc": ("ShareBasedCompensation", "StockBasedCompensation"),
    "dividends_paid": ("PaymentsOfDividendsCommonStock", "PaymentsOfDividends"),
    "buybacks": ("PaymentsForRepurchaseOfCommonStock", "PaymentsForRepurchaseOfEquity"),
}

_FY_RE = re.compile(r"^FY\s+(\d{4})$")
_Q_RE = re.compile(r"^Q([1-4])\s+(\d{4})$")
_MAX_ANNUAL = 14
_MAX_QUARTERS = 12


def _num(value: Any) -> float | None:
    try:
        if value is None:
            return None
        number = float(value)
        return number if number == number else None
    except (TypeError, ValueError):
        return None


def _period_end_grid(facts: Any, concept: str) -> dict[tuple[str, int], str]:
    grid: dict[tuple[str, int], str] = {}
    try:
        df = facts.time_series(concept, periods=40)
    except Exception:
        return grid
    if df is None or getattr(df, "empty", True):
        return grid
    if not {"period_end", "fiscal_period", "fiscal_year"} <= set(df.columns):
        return grid
    for _, row in df.iterrows():
        fp = row.get("fiscal_period")
        fy = row.get("fiscal_year")
        end = row.get("period_end")
        if fp is None or fy is None or end is None:
            continue
        grid.setdefault((str(fp), int(fy)), str(end)[:10])
    return grid


def _label_end(
    grid: dict[tuple[str, int], str],
    fp: str,
    year: int,
    fallback_year_end: str,
) -> str:
    return grid.get((fp, year)) or f"{year}-{fallback_year_end}"


def _statement_period_values(
    statement: Any,
    rows: dict[str, tuple[str, ...]],
) -> dict[str, dict[str, float]]:
    """Return ``{period_label: {canonical: value}}`` from one statement."""
    if statement is None:
        return {}
    periods = [str(period) for period in getattr(statement, "periods", []) or []]
    if not periods:
        return {}
    try:
        items = list(statement)
    except Exception:
        items = []

    by_concept: dict[str, Any] = {}
    for item in items:
        concept = str(getattr(item, "concept", "") or "").split(":")[-1].lower()
        if concept and concept not in by_concept:
            by_concept[concept] = item

    out: dict[str, dict[str, float]] = {period: {} for period in periods}
    for canonical, candidates in rows.items():
        item = next(
            (
                by_concept[candidate.lower()]
                for candidate in candidates
                if candidate.lower() in by_concept
            ),
            None,
        )
        if item is None:
            continue
        values = getattr(item, "values", {}) or {}
        for period in periods:
            value = _num(values.get(period))
            if value is not None:
                out[period][canonical] = value
    return out


def _merge_period_values(
    target: dict[str, dict[str, float]],
    incoming: dict[str, dict[str, float]],
) -> None:
    for period, values in incoming.items():
        target.setdefault(period, {}).update(values)


def _query_df(facts: Any, tag: str) -> Any | None:
    """Return the consolidated fact history for one us-gaap tag, or ``None``.

    ``by_concept`` defaults to a *substring* match (``"Assets"`` also matches
    ``AmortizationOfIntangibleAssets``), so we match the fully-qualified concept
    exactly and drop any dimensional (segment/geography) members, leaving only
    the consolidated fact.
    """
    # Each tag is queried several times per ticker (label discovery, canonical
    # assignment, table restatement); memoize on the per-ticker facts object.
    try:
        cache = facts._vl_query_cache  # type: ignore[attr-defined]
    except AttributeError:
        cache = {}
        try:
            facts._vl_query_cache = cache  # type: ignore[attr-defined]
        except Exception:
            cache = None
    if cache is not None and tag in cache:
        return cache[tag]

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            df = facts.query().by_concept(f"us-gaap:{tag}", exact=True).to_dataframe()
        except Exception:
            df = None
    if df is None or getattr(df, "empty", True):
        result = None
    elif not {"period_end", "filing_date", "numeric_value", "period_type"} <= set(df.columns):
        result = None
    else:
        if "dimensions" in df.columns:
            df = df[
                df["dimensions"].isna()
                | df["dimensions"].astype(str).isin({"", "{}", "None", "nan"})
            ]
        result = df
    if cache is not None:
        cache[tag] = result
    return result


def _full_year_rows(df: Any) -> Any:
    """Rows whose duration spans a full fiscal year (~52/53 weeks)."""
    import pandas as pd

    d = df[df["period_type"] == "duration"].copy()
    if d.empty:
        return d
    start = pd.to_datetime(d.get("period_start"), errors="coerce")
    end = pd.to_datetime(d["period_end"], errors="coerce")
    days = (end - start).dt.days
    return d[(days >= 330) & (days <= 400)]


def _annual_end_labels(facts: Any) -> dict[str, str]:
    """Map each annual ``period_end`` (YYYY-MM-DD) to its ``FY {year}`` label.

    Fiscal-year labelling follows the filer's own convention by taking the
    ``fiscal_year`` tag from the *earliest* filing that reported the period as
    primary — comparatives in later filings carry the filing's focus year, not
    the period's.  The oldest comparative-only period can therefore borrow a
    later focus year; we resolve that collision by keeping the most recent
    ``period_end`` for each FY label.
    """
    flow_tags: list[str] = []
    for tags in (*_INCOME_ROWS.values(), *_CASH_FLOW_ROWS.values()):
        flow_tags.extend(tags)
    end_to_fy: dict[str, tuple[str, int]] = {}  # period_end -> (earliest_filing, fy)
    for tag in dict.fromkeys(flow_tags):
        df = _query_df(facts, tag)
        if df is None:
            continue
        for _, row in _full_year_rows(df).iterrows():
            end = str(row["period_end"])[:10]
            fy = _num(row.get("fiscal_year"))
            filed = str(row.get("filing_date") or "")
            if fy is None or not filed:
                continue
            prev = end_to_fy.get(end)
            if prev is None or filed < prev[0]:
                end_to_fy[end] = (filed, int(fy))
    if not end_to_fy:
        return {}
    label_end: dict[int, str] = {}
    for end, (_, fy) in end_to_fy.items():
        if fy not in label_end or end > label_end[fy]:
            label_end[fy] = end
    return {end: f"FY {fy}" for fy, end in label_end.items()}


def _latest_filed_by_end(
    facts: Any,
    tag: str,
    *,
    instant: bool,
    annual_ends: set[str],
) -> dict[str, float]:
    """``{period_end: value}`` for one tag, taking the latest filing per end."""
    df = _query_df(facts, tag)
    if df is None:
        return {}
    rows = df[df["period_type"] == "instant"].copy() if instant else _full_year_rows(df)
    if rows.empty:
        return {}
    ends = rows["period_end"].astype(str).str[:10]
    rows = rows[ends.isin(annual_ends)]
    if rows.empty:
        return {}
    rows = rows.sort_values("filing_date")
    out: dict[str, float] = {}
    for end, group in rows.groupby(rows["period_end"].astype(str).str[:10]):
        value = _num(group.iloc[-1]["numeric_value"])
        if value is not None:
            out[str(end)] = value
    return out


def _annual_restatement_overrides(facts: Any) -> dict[str, dict[str, float]]:
    """Latest-filed annual values per FY label and canonical, keyed off ``period_end``.

    EdgarTools' ``income_statement(period="annual")`` reports each period as it
    was *originally* filed, so a value that was later restated in a subsequent
    10-K (PPSI's FY2023 revenue: $41.5M originally, $11.1M restated) keeps the
    stale figure.  Here we walk the raw fact history per tag and, for every
    full-year period, pick the value from the *latest* filing — the restated
    one wins.
    """
    end_label = _annual_end_labels(facts)
    if not end_label:
        return {}
    annual_ends = set(end_label)
    out: dict[str, dict[str, float]] = {}

    def assign(rows: dict[str, tuple[str, ...]], *, instant: bool) -> None:
        for canonical, tags in rows.items():
            for tag in tags:
                for end, value in _latest_filed_by_end(
                    facts, tag, instant=instant, annual_ends=annual_ends
                ).items():
                    label = end_label.get(end)
                    if not label:
                        continue
                    bucket = out.setdefault(label, {})
                    bucket.setdefault(canonical, value)  # higher-priority tag wins

    assign(_INCOME_ROWS, instant=False)
    assign(_CASH_FLOW_ROWS, instant=False)
    assign(_BALANCE_ROWS, instant=True)
    return out


# us-gaap local-name -> whether the concept is a balance-sheet instant.
_INSTANT_TAGS: frozenset[str] = frozenset(
    tag for tags in _BALANCE_ROWS.values() for tag in tags
)


def _restate_table(facts: Any, table: dict[str, Any], end_label: dict[str, str]) -> None:
    """Rewrite an annual statement table's cells with latest-filed values.

    Operates in place on the dict produced by :func:`_dataframe_table`.  Each
    row carries its own ``concept`` (a us-gaap local name), so we replace its
    per-period cells with that exact concept's restated value — keeping rows
    self-consistent rather than collapsing to a canonical.
    """
    if not end_label or table.get("cadence") != "annual":
        return
    periods = table.get("periods") or []
    if not periods:
        return
    annual_ends = set(end_label)
    label_to_end = {label: end for end, label in end_label.items()}
    cache: dict[str, dict[str, float]] = {}
    for row in table.get("rows", []):
        concept = (row.get("concept") or "").split(":")[-1]
        if not concept:
            continue
        if concept not in cache:
            cache[concept] = _latest_filed_by_end(
                facts,
                concept,
                instant=concept in _INSTANT_TAGS,
                annual_ends=annual_ends,
            )
        latest = cache[concept]
        if not latest:
            continue
        values = row.get("values") or []
        for index, period in enumerate(periods):
            end = label_to_end.get(str(period))
            if end and end in latest and index < len(values):
                values[index] = latest[end]


def _raw_fact_value(facts: Any, concepts: tuple[str, ...], label: str) -> float | None:
    for concept in concepts:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                fact = facts.get_fact(f"us-gaap:{concept}", label)
            except Exception:
                fact = None
        value = _num(getattr(fact, "numeric_value", None)) if fact is not None else None
        if value is not None:
            return value
    return None


def _operating_impairment(facts: Any, label: str) -> float:
    combined = _raw_fact_value(
        facts,
        ("GoodwillAndIntangibleAssetImpairment",),
        label,
    )
    if combined is not None:
        return combined
    goodwill = _raw_fact_value(facts, ("GoodwillImpairmentLoss",), label) or 0.0
    intangible = _raw_fact_value(
        facts,
        (
            "ImpairmentOfIntangibleAssetsExcludingGoodwill",
            "ImpairmentOfIntangibleAssetsFinitelived",
            "ImpairmentOfIntangibleAssetsIndefinitelivedExcludingGoodwill",
        ),
        label,
    ) or 0.0
    return goodwill + intangible


def _derive_insurer_gross_profit(
    bucket: dict[str, float],
    *,
    impairment: float = 0.0,
) -> None:
    if bucket.get("gross_profit") is not None or bucket.get("cost_of_revenue") is not None:
        return
    if bucket.get("_insurance_claims") is None:
        return
    operating_income = bucket.get("operating_income")
    sga = bucket.get("sga")
    if operating_income is None or sga is None:
        return
    bucket["gross_profit"] = operating_income + sga + impairment


def _json_number(value: Any) -> float | None:
    number = _num(value)
    return number


def _dataframe_table(
    dataframe: Any,
    *,
    cadence: str,
    title: str,
) -> dict[str, Any]:
    """Serialize an EdgarTools statement DataFrame for the stock-page table."""
    if dataframe is None or getattr(dataframe, "empty", True):
        return {
            "title": title,
            "cadence": cadence,
            "periods": [],
            "rows": [],
        }

    metadata_columns = {
        "concept",
        "label",
        "depth",
        "is_abstract",
        "is_total",
        "section",
        "confidence",
    }
    periods = [
        str(column)
        for column in dataframe.columns
        if str(column) not in metadata_columns
    ]
    index_has_concepts = dataframe.index.name == "concept"
    rows: list[dict[str, Any]] = []
    for position, (index, row) in enumerate(dataframe.iterrows()):
        concept = str(index) if index_has_concepts else None
        label = str(row.get("label") or concept or "")
        if not label:
            continue
        rows.append(
            {
                "concept": concept,
                "label": label,
                "depth": int(_num(row.get("depth")) or 0),
                "is_abstract": bool(row.get("is_abstract", False)),
                "is_total": bool(row.get("is_total", False)),
                "section": (
                    str(row.get("section"))
                    if row.get("section") is not None
                    and str(row.get("section")) != "nan"
                    else None
                ),
                "values": [_json_number(row.get(period)) for period in periods],
                "position": position,
            }
        )
    return {
        "title": title,
        "cadence": cadence,
        "periods": periods,
        "rows": rows,
    }


def build_normalized_statements(ticker: str) -> dict[str, Any] | None:
    """Return EdgarTools' normalized statement tables for direct display."""
    _ensure_identity()
    from edgar import Company

    try:
        company = Company(ticker.upper().strip())
        facts = company.get_facts()
    except Exception as exc:  # noqa: BLE001
        log.info("edgar: no normalized statements for %s (%s)", ticker, exc)
        return None
    if facts is None:
        return None

    requests = (
        (
            "annual",
            facts.income_statement,
            {"period": "annual", "periods": 5, "as_dataframe": True},
            "Income Statement",
            "annual",
        ),
        (
            "quarterly",
            facts.income_statement,
            {"period": "quarterly", "periods": 8, "as_dataframe": True},
            "Income Statement",
            "quarterly",
        ),
        (
            "ttm",
            facts.income_statement,
            {"period": "ttm", "as_dataframe": True},
            "Income Statement",
            "ttm",
        ),
        (
            "balance",
            facts.balance_sheet,
            {"period": "annual", "periods": 5, "as_dataframe": True},
            "Balance Sheet",
            "annual",
        ),
        (
            "cashflow",
            facts.cashflow_statement,
            {"period": "annual", "periods": 5, "as_dataframe": True},
            "Cash Flow Statement",
            "annual",
        ),
    )

    end_label = _annual_end_labels(facts)
    tables: dict[str, Any] = {}
    for key, method, kwargs, title, cadence in requests:
        try:
            dataframe = method(**kwargs)
        except Exception as exc:  # noqa: BLE001
            log.info("edgar: %s statement unavailable for %s (%s)", key, ticker, exc)
            dataframe = None
        table = _dataframe_table(
            dataframe,
            cadence=cadence,
            title=title,
        )
        _restate_table(facts, table, end_label)
        tables[key] = table
    return tables


def _period_end_for_label(
    facts: Any,
    label: str,
    *,
    grid: dict[tuple[str, int], str],
    fallback_year_end: str,
) -> str:
    match = _FY_RE.match(label) or _Q_RE.match(label)
    if match is None:
        return ""
    if label.startswith("FY"):
        fp, year = "FY", int(_FY_RE.match(label).group(1))
    else:
        qmatch = _Q_RE.match(label)
        fp, year = f"Q{qmatch.group(1)}", int(qmatch.group(2))

    for concept in ("NetIncomeLoss", "ProfitLoss", "Assets"):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                fact = facts.get_fact(f"us-gaap:{concept}", label)
            except Exception:
                fact = None
        end = getattr(fact, "period_end", None) if fact is not None else None
        if end is not None:
            return str(end)[:10]

    # Q4 is commonly represented only by the annual filing.
    if fp == "Q4":
        annual_end = _period_end_for_label(
            facts,
            f"FY {year}",
            grid=grid,
            fallback_year_end=fallback_year_end,
        )
        if annual_end:
            return annual_end
    return _label_end(grid, fp, year, fallback_year_end)


def build_normalized_facts(ticker: str) -> NormalizedFacts | None:
    """Build normalized facts for a US filer through EdgarTools."""
    _ensure_identity()
    from edgar import Company

    try:
        company = Company(ticker.upper().strip())
        facts = company.get_facts()
    except Exception as exc:  # noqa: BLE001
        log.info("edgar: no facts for %s (%s)", ticker, exc)
        return None
    if facts is None:
        return None

    fy_end = "12-31"
    try:
        fye = getattr(company, "fiscal_year_end", None)
        if fye and len(str(fye)) == 4:
            fy_end = f"{str(fye)[:2]}-{str(fye)[2:]}"
    except Exception:
        pass

    end_grid = _period_end_grid(facts, "net_income")
    if not end_grid:
        end_grid = _period_end_grid(facts, "total_assets")

    def statement(name: str, period: str, periods: int) -> Any | None:
        try:
            return getattr(facts, name)(periods=periods, period=period)
        except Exception:
            return None

    annual_values: dict[str, dict[str, float]] = {}
    quarterly_values: dict[str, dict[str, float]] = {}
    for name, rows in (
        ("income_statement", _INCOME_ROWS),
        ("balance_sheet", _BALANCE_ROWS),
        ("cashflow_statement", _CASH_FLOW_ROWS),
    ):
        _merge_period_values(
            annual_values,
            _statement_period_values(statement(name, "annual", _MAX_ANNUAL), rows),
        )
        _merge_period_values(
            quarterly_values,
            _statement_period_values(statement(name, "quarterly", _MAX_QUARTERS), rows),
        )

    # Restated values from later filings win over the originally-filed figures
    # that the annual statement reports (see _annual_restatement_overrides).
    _merge_period_values(annual_values, _annual_restatement_overrides(facts))

    annual_labels = sorted(
        (period for period in annual_values if _FY_RE.match(period)),
        key=lambda period: int(_FY_RE.match(period).group(1)),
    )
    quarter_labels = sorted(
        (period for period in quarterly_values if _Q_RE.match(period)),
        key=lambda period: (
            int(_Q_RE.match(period).group(2)),
            int(_Q_RE.match(period).group(1)),
        ),
    )

    annual: dict[str, list[Fact]] = {}
    quarterly: dict[str, list[Fact]] = {}
    point_in_time: dict[str, list[Fact]] = {}

    def standardized(name: str, label: str) -> float | None:
        if not name:
            return None
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                return _num(facts.get_concept(name, period=label))
            except Exception:
                return None

    fy_years = [int(_FY_RE.match(label).group(1)) for label in annual_labels]
    fy_years = fy_years[-_MAX_ANNUAL:]
    annual_vals: dict[int, dict[str, float]] = {year: {} for year in fy_years}
    for year in fy_years:
        label = f"FY {year}"
        bucket = annual_vals[year]
        bucket.update(annual_values.get(label, {}))
        for canonical, name in {
            **_FLOW_CONCEPTS,
            **_EPS_CONCEPTS,
            **_INSTANT_CONCEPTS,
        }.items():
            if canonical in bucket:
                continue
            value = standardized(name, label)
            if value is not None:
                bucket[canonical] = value

        if (
            bucket.get("_insurance_claims") is not None
            and bucket.get("gross_profit") is None
            and bucket.get("cost_of_revenue") is None
        ):
            _derive_insurer_gross_profit(
                bucket,
                impairment=_operating_impairment(facts, label),
            )
        if "short_term_debt" in bucket or "long_term_debt" in bucket:
            bucket["total_debt"] = (
                bucket.get("short_term_debt", 0.0)
                + bucket.get("long_term_debt", 0.0)
            )
        if "liabilities" in bucket and "liabilities_current" in bucket:
            bucket["liabilities_noncurrent"] = (
                bucket["liabilities"] - bucket["liabilities_current"]
            )
        for shares_key, eps_key in (
            ("shares_diluted", "eps_diluted"),
            ("shares_basic", "eps_basic"),
        ):
            if shares_key in bucket:
                continue
            net_income = bucket.get("net_income")
            eps = bucket.get(eps_key)
            if net_income is not None and eps not in (None, 0):
                bucket[shares_key] = net_income / eps

        end = _period_end_for_label(
            facts,
            label,
            grid=end_grid,
            fallback_year_end=fy_end,
        )
        for canonical, value in bucket.items():
            if canonical.startswith("_"):
                continue
            annual.setdefault(canonical, []).append(
                Fact(
                    value=value,
                    end=end,
                    fy=year,
                    fp="FY",
                    form="10-K",
                    filed=None,
                )
            )

    for shares_key in ("shares_diluted", "shares_basic"):
        if len(annual.get(shares_key, [])) >= 2:
            annual[shares_key] = _split_adjust_shares(annual[shares_key])

    quarters_by_year: dict[int, list[int]] = {}
    for label in quarter_labels:
        match = _Q_RE.match(label)
        quarter, year = int(match.group(1)), int(match.group(2))
        quarters_by_year.setdefault(year, []).append(quarter)

    for year in sorted(quarters_by_year)[-4:]:
        quarters = sorted(set(quarters_by_year[year]))
        buckets = {
            quarter: dict(quarterly_values.get(f"Q{quarter} {year}", {}))
            for quarter in quarters
        }

        # Instant values are direct snapshots, so standardized period fallbacks
        # are safe without any duration conversion.
        for quarter, bucket in buckets.items():
            label = f"Q{quarter} {year}"
            for canonical, name in _INSTANT_CONCEPTS.items():
                if canonical in bucket:
                    continue
                value = standardized(name, label)
                if value is not None:
                    bucket[canonical] = value

        # Normalized statement quarters are already discrete. If a row is
        # absent, preserve the prior YTD-differencing fallback.
        for canonical, name in {**_FLOW_CONCEPTS, **_EPS_CONCEPTS}.items():
            ytd = {
                quarter: standardized(name, f"Q{quarter} {year}")
                for quarter in quarters
            }
            fiscal_total = annual_vals.get(year, {}).get(canonical)
            previous = 0.0
            for quarter in (1, 2, 3, 4):
                if quarter not in buckets:
                    continue
                if canonical in buckets[quarter]:
                    if ytd.get(quarter) is not None:
                        previous = ytd[quarter]
                    continue
                if quarter < 4:
                    current = ytd.get(quarter)
                    if current is None:
                        continue
                    buckets[quarter][canonical] = current - previous
                    previous = current
                else:
                    ytd_q3 = ytd.get(3)
                    if fiscal_total is not None and ytd_q3 is not None:
                        buckets[quarter][canonical] = fiscal_total - ytd_q3

        # Some Q4 rows are deliberately left blank by EdgarTools. Fill only
        # when the fiscal total and all first three discrete quarters exist.
        if 4 in buckets and all(quarter in buckets for quarter in (1, 2, 3)):
            for canonical in {**_FLOW_CONCEPTS, **_EPS_CONCEPTS}:
                if canonical in buckets[4]:
                    continue
                fiscal_total = annual_vals.get(year, {}).get(canonical)
                first_three = [
                    buckets[quarter].get(canonical) for quarter in (1, 2, 3)
                ]
                if fiscal_total is not None and all(
                    value is not None for value in first_three
                ):
                    buckets[4][canonical] = fiscal_total - sum(first_three)

        for quarter, bucket in buckets.items():
            label = f"Q{quarter} {year}"
            if (
                bucket.get("_insurance_claims") is not None
                and bucket.get("gross_profit") is None
                and bucket.get("cost_of_revenue") is None
            ):
                _derive_insurer_gross_profit(
                    bucket,
                    impairment=_operating_impairment(facts, label),
                )
            if "short_term_debt" in bucket or "long_term_debt" in bucket:
                bucket["total_debt"] = (
                    bucket.get("short_term_debt", 0.0)
                    + bucket.get("long_term_debt", 0.0)
                )
            for shares_key, eps_key in (
                ("shares_diluted", "eps_diluted"),
                ("shares_basic", "eps_basic"),
            ):
                if shares_key in bucket:
                    continue
                net_income = bucket.get("net_income")
                eps = bucket.get(eps_key)
                if net_income is not None and eps not in (None, 0):
                    bucket[shares_key] = net_income / eps

            end = _period_end_for_label(
                facts,
                label,
                grid=end_grid,
                fallback_year_end=fy_end,
            )
            for canonical, value in bucket.items():
                if canonical.startswith("_"):
                    continue
                quarterly.setdefault(canonical, []).append(
                    Fact(
                        value=value,
                        end=end,
                        fy=year,
                        fp=f"Q{quarter}",
                        form="10-Q",
                        filed=None,
                    )
                )

    for canonical in quarterly:
        quarterly[canonical].sort(
            key=lambda fact: (fact.end or "", fact.fy or 0, fact.fp or "")
        )

    try:
        shares_out = _num(getattr(facts, "shares_outstanding", None))
        if shares_out is None and annual_labels:
            shares_out = standardized(
                "common_shares_outstanding",
                annual_labels[-1],
            )
        if shares_out is not None:
            source_fact = getattr(facts, "shares_outstanding_fact", None)
            end = str(getattr(source_fact, "period_end", "") or "")[:10]
            point_in_time["shares_outstanding"] = [
                Fact(
                    value=shares_out,
                    end=end,
                    fy=None,
                    fp=None,
                    form=None,
                    filed=None,
                )
            ]
    except Exception:
        pass

    if not annual and not quarterly:
        return None
    return NormalizedFacts(
        annual=annual,
        quarterly=quarterly,
        point_in_time=point_in_time,
        reporting_currency=_reporting_currency(facts),
    )


def _reporting_currency(facts: Any) -> str | None:
    """Most common monetary unit on the consolidated Assets/Revenue facts."""
    for tag in ("Assets", "Revenues", "NetIncomeLoss"):
        df = _query_df(facts, tag)
        if df is None or "unit" not in df.columns:
            continue
        units = df["unit"].dropna().astype(str)
        units = units[units.str.fullmatch(r"[A-Z]{3}")]
        if not units.empty:
            return str(units.value_counts().idxmax())
    return None
