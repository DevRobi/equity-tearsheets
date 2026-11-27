"""Ratio calculations derived from normalized SEC facts + market data.

All inputs are either annual or TTM values - we never mix.  Per-share metrics
use diluted share counts.  Where a value is not available from SEC filings
we return None rather than silently zero it out (so the UI can show "-").
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from ..sources.sec import (
    NormalizedFacts,
    latest_annual_value,
    most_recent_balance,
    most_recent_total_liabilities,
    ttm_value,
)


def _safe_div(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def _cagr(start: float | None, end: float | None, years: int) -> float | None:
    # CAGR is only defined for strictly positive start and end values. If
    # `end` is <= 0 while `start` is positive, `(end/start) ** (1/years)` in
    # Python silently returns a *complex* number (e.g. (-0.5)**(1/3)), which
    # then breaks any downstream `>` comparison with a real number.
    if start is None or end is None or years <= 0:
        return None
    if start <= 0 or end <= 0:
        return None
    try:
        return (end / start) ** (1 / years) - 1
    except Exception:
        return None


def _yoy(curr: float | None, prev: float | None) -> float | None:
    if curr is None or prev is None or prev == 0:
        return None
    return (curr - prev) / abs(prev)


def _cagr_n_series(series: list[float], n: int) -> float | None:
    if len(series) < n + 1:
        return None
    return _cagr(series[-(n + 1)], series[-1], n)


def _cagrs_1_through_5(series: list[float]) -> tuple[float | None, float | None, float | None, float | None, float | None]:
    return (
        _cagr_n_series(series, 1),
        _cagr_n_series(series, 2),
        _cagr_n_series(series, 3),
        _cagr_n_series(series, 4),
        _cagr_n_series(series, 5),
    )


# ---------------------------------------------------------------------------
# Aggregated statement snapshots
# ---------------------------------------------------------------------------


@dataclass
class AnnualRow:
    fy: int
    end: str
    revenue: float | None
    cost_of_revenue: float | None
    gross_profit: float | None
    rnd: float | None
    sga: float | None
    operating_income: float | None
    da: float | None
    ebitda: float | None
    net_income: float | None
    eps_diluted: float | None
    shares_diluted: float | None
    # Balance sheet / flow columns also included for a single "statements" table
    assets: float | None = None
    equity: float | None = None
    cash: float | None = None
    short_term_investments: float | None = None
    receivables: float | None = None
    inventory: float | None = None
    current_assets: float | None = None
    ppe: float | None = None
    goodwill: float | None = None
    intangibles: float | None = None
    accounts_payable: float | None = None
    current_liabilities: float | None = None
    short_term_debt: float | None = None
    long_term_debt: float | None = None
    total_debt: float | None = None
    retained_earnings: float | None = None
    cfo: float | None = None
    capex: float | None = None
    fcf: float | None = None
    sbc: float | None = None
    dividends_paid: float | None = None
    buybacks: float | None = None
    total_liabilities: float | None = None
    fp: str | None = None  # Q1–Q4 for quarterly rows


def annual_fiscal_period_ends(nf: NormalizedFacts) -> list[str]:
    """Distinct fiscal period-end dates from the unified annual table (for price lookups)."""
    return [r.end for r in _collect_annual(nf)]


def _collect_annual(nf: NormalizedFacts) -> list[AnnualRow]:
    """Build a unified annual table keyed by fiscal period end.

    SEC companyfacts can report comparative years in a later 10-K with the
    filing fiscal year in ``fy``.  Alphabet, for example, discloses 2023 and
    2024 revenue comparatives in its FY2025 10-K with ``fy=2025``.  Keying the
    unified table by ``fy`` collapses those distinct periods into one row, so
    use the period end date as the stable identifier.
    """
    years: dict[str, dict[str, Any]] = {}
    for canonical, rows in nf.annual.items():
        for f in rows:
            if not f.end:
                continue
            try:
                display_fy = int(str(f.end)[:4])
            except Exception:
                display_fy = f.fy
            if display_fy is None:
                continue
            bucket = years.setdefault(f.end, {"fy": display_fy, "end": f.end})
            bucket[canonical] = f.value

    out: list[AnnualRow] = []
    for end in sorted(years):
        b = years[end]
        # Drop mis-tagged "fiscal years" that only carry e.g. a current share-count
        # fact with no income statement or balance sheet (pollutes CAGR endpoints).
        if not any(
            b.get(k) is not None
            for k in (
                "revenue",
                "net_income",
                "assets",
                "operating_income",
                "liabilities",
                "cfo",
            )
        ):
            continue
        rev = b.get("revenue")
        cogs = b.get("cost_of_revenue")
        gp = b.get("gross_profit")
        if gp is None and rev is not None and cogs is not None:
            gp = rev - cogs
        ebit = b.get("operating_income")
        da = b.get("da")
        ebitda = None
        if ebit is not None and da is not None:
            ebitda = ebit + da
        capex = b.get("capex")
        fcf = None
        cfo = b.get("cfo")
        if cfo is not None and capex is not None:
            fcf = cfo - capex
        out.append(
            AnnualRow(
                fy=b["fy"],
                end=b["end"],
                revenue=rev,
                cost_of_revenue=cogs,
                gross_profit=gp,
                rnd=b.get("rnd"),
                sga=b.get("sga"),
                operating_income=ebit,
                da=da,
                ebitda=ebitda,
                net_income=b.get("net_income"),
                eps_diluted=b.get("eps_diluted"),
                shares_diluted=b.get("shares_diluted"),
                assets=b.get("assets"),
                equity=b.get("equity"),
                cash=b.get("cash"),
                short_term_investments=b.get("short_term_investments"),
                receivables=b.get("receivables"),
                inventory=b.get("inventory"),
                current_assets=b.get("assets_current"),
                ppe=b.get("ppe"),
                goodwill=b.get("goodwill"),
                intangibles=b.get("intangibles"),
                accounts_payable=b.get("accounts_payable"),
                current_liabilities=b.get("liabilities_current"),
                short_term_debt=b.get("short_term_debt"),
                long_term_debt=b.get("long_term_debt"),
                total_debt=b.get("total_debt"),
                retained_earnings=b.get("retained_earnings"),
                cfo=cfo,
                capex=capex,
                fcf=fcf,
                sbc=b.get("sbc"),
                dividends_paid=b.get("dividends_paid"),
                buybacks=b.get("buybacks"),
                total_liabilities=b.get("liabilities"),
                fp=None,
            )
        )
    return out


# When building a unified quarter column, take ``fp`` / ``fy`` only from flow
# statements. Balance-sheet instant facts repeat the same ``end`` across 10-Q
# comparative columns with inconsistent ``fp`` (e.g. prior fiscal year-end tagged
# as Q3 in a later 10-Q), which would otherwise create duplicate "Q3" columns or
# blank income rows.
_QUARTER_LABEL_FROM: tuple[str, ...] = (
    "revenue",
    "net_income",
    "operating_income",
    "cfo",
    "eps_diluted",
)


def _collect_quarterly(nf: NormalizedFacts) -> list[AnnualRow]:
    """Unified quarterly snapshots keyed by period-end date (10-Q / 10-K)."""
    by_end: dict[str, dict[str, Any]] = {}
    for canonical, rows in nf.quarterly.items():
        for f in rows:
            if not f.end:
                continue
            bucket = by_end.setdefault(
                f.end,
                {"end": f.end, "fy": None, "fp": None},
            )
            bucket[canonical] = f.value
            if canonical in _QUARTER_LABEL_FROM:
                if f.fy is not None:
                    bucket["fy"] = f.fy
                if f.fp is not None:
                    bucket["fp"] = f.fp

    out: list[AnnualRow] = []
    for end in sorted(by_end):
        b = by_end[end]
        if not any(
            b.get(k) is not None
            for k in (
                "revenue",
                "net_income",
                "operating_income",
                "cfo",
            )
        ):
            continue
        fy = b.get("fy")
        if fy is None:
            try:
                fy = int(str(end)[:4])
            except Exception:
                fy = 0
        if fy == 0:
            continue
        fp = b.get("fp")
        rev = b.get("revenue")
        cogs = b.get("cost_of_revenue")
        gp = b.get("gross_profit")
        if gp is None and rev is not None and cogs is not None:
            gp = rev - cogs
        ebit = b.get("operating_income")
        da = b.get("da")
        ebitda = None
        if ebit is not None and da is not None:
            ebitda = ebit + da
        capex = b.get("capex")
        fcf = None
        cfo = b.get("cfo")
        if cfo is not None and capex is not None:
            fcf = cfo - capex
        out.append(
            AnnualRow(
                fy=fy,
                end=b["end"],
                revenue=rev,
                cost_of_revenue=cogs,
                gross_profit=gp,
                rnd=b.get("rnd"),
                sga=b.get("sga"),
                operating_income=ebit,
                da=da,
                ebitda=ebitda,
                net_income=b.get("net_income"),
                eps_diluted=b.get("eps_diluted"),
                shares_diluted=b.get("shares_diluted"),
                assets=b.get("assets"),
                equity=b.get("equity"),
                cash=b.get("cash"),
                short_term_investments=b.get("short_term_investments"),
                receivables=b.get("receivables"),
                inventory=b.get("inventory"),
                current_assets=b.get("assets_current"),
                ppe=b.get("ppe"),
                goodwill=b.get("goodwill"),
                intangibles=b.get("intangibles"),
                accounts_payable=b.get("accounts_payable"),
                current_liabilities=b.get("liabilities_current"),
                short_term_debt=b.get("short_term_debt"),
                long_term_debt=b.get("long_term_debt"),
                total_debt=b.get("total_debt"),
                retained_earnings=b.get("retained_earnings"),
                cfo=cfo,
                capex=capex,
                fcf=fcf,
                sbc=b.get("sbc"),
                dividends_paid=b.get("dividends_paid"),
                buybacks=b.get("buybacks"),
                total_liabilities=b.get("liabilities"),
                fp=fp if isinstance(fp, str) else None,
            )
        )
    return out


# ---------------------------------------------------------------------------
# TTM aggregation
# ---------------------------------------------------------------------------


@dataclass
class TTM:
    revenue: float | None
    gross_profit: float | None
    operating_income: float | None
    net_income: float | None
    da: float | None
    ebitda: float | None
    cfo: float | None
    capex: float | None
    fcf: float | None
    sbc: float | None
    rnd: float | None
    sga: float | None
    eps_diluted: float | None   # sum of quarterly diluted EPS
    shares_diluted: float | None  # average of last 4Q
    dividends_paid: float | None
    buybacks: float | None


def _flow_value(nf: NormalizedFacts, canonical: str, *, average: bool = False) -> float | None:
    """Use quarterly TTM only when it is at least as current as the annual fact.

    Foreign private issuers often file annual 20-Fs without quarterly 10-Q XBRL.
    They may still have old quarterly facts in Company Facts; summing those old
    quarters instead of the newer 20-F produces stale or sign-flipped ratios.
    """
    annual = nf.annual.get(canonical, [])
    quarterly = nf.quarterly.get(canonical, [])
    latest_annual_end = max((f.end for f in annual if f.end), default="")
    latest_quarter_end = max((f.end for f in quarterly if f.end), default="")
    last_four = quarterly[-4:]
    consecutive_quarters = False
    if len(last_four) == 4:
        try:
            quarter_dates = [date.fromisoformat(f.end[:10]) for f in last_four]
            gaps = [(curr - prev).days for prev, curr in zip(quarter_dates, quarter_dates[1:])]
            consecutive_quarters = all(45 <= gap <= 150 for gap in gaps)
        except (TypeError, ValueError):
            consecutive_quarters = False
    if consecutive_quarters and latest_quarter_end >= latest_annual_end:
        if average:
            # Share counts are a level, not a flow: average the 4 quarters
            # rather than summing them (summing inflated TTM shares 4x).
            return sum(f.value for f in last_four) / 4
        value = ttm_value(nf, canonical)
        if value is not None:
            return value
    return latest_annual_value(nf, canonical)


def _ttm(nf: NormalizedFacts) -> TTM:
    rev = _flow_value(nf, "revenue")
    gp = _flow_value(nf, "gross_profit")
    cogs = _flow_value(nf, "cost_of_revenue")
    if gp is None and rev is not None and cogs is not None:
        gp = rev - cogs
    ebit = _flow_value(nf, "operating_income")
    da = _flow_value(nf, "da")
    ebitda = None
    if ebit is not None and da is not None:
        ebitda = ebit + da
    cfo = _flow_value(nf, "cfo")
    capex = _flow_value(nf, "capex")
    fcf = None
    if cfo is not None and capex is not None:
        fcf = cfo - capex
    # EPS (diluted) is a per-share value reported quarterly; summing 4Q gives TTM EPS
    eps_ttm = _flow_value(nf, "eps_diluted")
    shares_avg = _flow_value(nf, "shares_diluted", average=True)
    return TTM(
        revenue=rev,
        gross_profit=gp,
        operating_income=ebit,
        net_income=_flow_value(nf, "net_income"),
        da=da,
        ebitda=ebitda,
        cfo=cfo,
        capex=capex,
        fcf=fcf,
        sbc=_flow_value(nf, "sbc"),
        rnd=_flow_value(nf, "rnd"),
        sga=_flow_value(nf, "sga"),
        eps_diluted=eps_ttm,
        shares_diluted=shares_avg,
        dividends_paid=_flow_value(nf, "dividends_paid"),
        buybacks=_flow_value(nf, "buybacks"),
    )


# ---------------------------------------------------------------------------
# Headline valuation + quality ratios
# ---------------------------------------------------------------------------


@dataclass
class ValuationRatios:
    price: float | None
    market_cap: float | None
    enterprise_value: float | None
    net_cash: float | None
    shares_outstanding: float | None

    pe_ttm: float | None
    peg: float | None
    p_fcf: float | None
    p_book: float | None
    p_sales: float | None
    ev_ebitda: float | None
    ev_ebit: float | None
    ev_fcf: float | None
    ev_sales: float | None

    earnings_yield: float | None
    owner_earnings_yield: float | None
    fcf_yield: float | None
    dividend_yield: float | None


@dataclass
class MarginRatios:
    gross: float | None
    ebitda: float | None
    ebit: float | None
    net: float | None
    fcf: float | None


@dataclass
class ReturnRatios:
    roic: float | None
    roce: float | None
    roe: float | None
    roa: float | None
    asset_turnover: float | None


@dataclass
class QualityRatios:
    fcf_to_ni: float | None
    sbc_to_ni: float | None
    sbc_to_revenue: float | None
    capex_to_da: float | None


@dataclass
class GrowthRatios:
    # CAGR over 1–5 fiscal years (using the last N+1 annual observations).
    revenue_1y: float | None
    revenue_2y: float | None
    revenue_3y: float | None
    revenue_4y: float | None
    revenue_5y: float | None
    eps_1y: float | None
    eps_2y: float | None
    eps_3y: float | None
    eps_4y: float | None
    eps_5y: float | None
    fcf_1y: float | None
    fcf_2y: float | None
    fcf_3y: float | None
    fcf_4y: float | None
    fcf_5y: float | None
    dividend_1y: float | None
    dividend_2y: float | None
    dividend_3y: float | None
    dividend_4y: float | None
    dividend_5y: float | None
    # Market cap = split-adjusted close on last trading day on or before FY end ×
    # diluted shares from filings (same window as other growth rows).
    market_cap_1y: float | None
    market_cap_2y: float | None
    market_cap_3y: float | None
    market_cap_4y: float | None
    market_cap_5y: float | None
    total_liabilities_1y: float | None
    total_liabilities_2y: float | None
    total_liabilities_3y: float | None
    total_liabilities_4y: float | None
    total_liabilities_5y: float | None
    shares_out_1y: float | None
    shares_out_2y: float | None
    shares_out_3y: float | None
    shares_out_4y: float | None
    shares_out_5y: float | None
    revenue_yoy: float | None
    fcf_positive_yoy_years: int | None


@dataclass
class BalanceSheetSnapshot:
    as_of: str | None
    cash_and_st_invest: float | None
    total_debt: float | None
    net_cash: float | None
    total_assets: float | None
    current_assets: float | None
    current_liabilities: float | None
    total_liabilities: float | None
    total_equity: float | None
    net_current_asset_value: float | None
    ncav_to_market_cap: float | None
    goodwill_and_intangibles: float | None
    tangible_book_per_share: float | None

    debt_to_equity: float | None
    net_debt_to_ebitda: float | None
    interest_coverage: float | None
    current_ratio: float | None
    quick_ratio: float | None


@dataclass
class CapitalAllocation:
    fiscal_year: int | None
    capex: float | None
    capex_to_revenue: float | None
    sbc: float | None
    dividends_paid: float | None
    buybacks: float | None
    total_returned: float | None
    shareholder_yield: float | None   # (divs + net buybacks) / mkt cap


@dataclass
class DividendInfo:
    annual_dps: float | None
    yield_: float | None
    payout_ratio: float | None
    yield_basis: str | None = None


# ---------------------------------------------------------------------------
# Compute everything
# ---------------------------------------------------------------------------


def _latest_balance(nf: NormalizedFacts, canonical: str) -> float | None:
    f = most_recent_balance(nf, canonical)
    return f.value if f else None


def _balance_values(nf: NormalizedFacts, canonical: str) -> dict[str, float]:
    """Balance-sheet observations keyed by date, with quarterly facts preferred."""
    values: dict[str, float] = {}
    for fact in nf.annual.get(canonical, []):
        if fact.end:
            values[fact.end] = fact.value
    for fact in nf.quarterly.get(canonical, []):
        if fact.end:
            values[fact.end] = fact.value
    return values


def _average_balance(nf: NormalizedFacts, canonical: str) -> float | None:
    """Average the latest balance with the closest observation about one year earlier."""
    values = _balance_values(nf, canonical)
    if not values:
        return None
    ends = sorted(values)
    latest_end = ends[-1]
    latest = values[latest_end]
    try:
        latest_date = date.fromisoformat(latest_end[:10])
    except ValueError:
        return latest

    prior_candidates: list[tuple[int, float]] = []
    for end in ends[:-1]:
        try:
            age = (latest_date - date.fromisoformat(end[:10])).days
        except ValueError:
            continue
        if 270 <= age <= 460:
            prior_candidates.append((abs(age - 365), values[end]))
    if not prior_candidates:
        return latest
    prior = min(prior_candidates, key=lambda item: item[0])[1]
    return (latest + prior) / 2


def compute_all(
    nf: NormalizedFacts,
    *,
    price: float | None,
    shares_outstanding: float | None,
    market_cap_override: float | None = None,
    fifty_two_week: tuple[float | None, float | None] | None = None,
    fy_end_adj_close: dict[str, float] | None = None,
    fy_dividend_dps: dict[str, float] | None = None,
    ttm_dividend_dps: float | None = None,
) -> dict[str, Any]:
    """Return a dict-of-dataclasses (converted to dicts) for JSON serialization."""
    annual = _collect_annual(nf)
    quarterly = _collect_quarterly(nf)
    ttm = _ttm(nf)

    # Balance sheet snapshot (most recent, 10-Q preferred)
    cash = _latest_balance(nf, "cash") or 0.0
    sti = _latest_balance(nf, "short_term_investments") or 0.0
    cash_and_sti: float | None = None
    if _latest_balance(nf, "cash") is not None or _latest_balance(nf, "short_term_investments") is not None:
        cash_and_sti = cash + sti
    std = _latest_balance(nf, "short_term_debt") or 0.0
    ltd = _latest_balance(nf, "long_term_debt") or 0.0
    total_debt: float | None = None
    if _latest_balance(nf, "short_term_debt") is not None or _latest_balance(nf, "long_term_debt") is not None:
        total_debt = std + ltd
    elif _latest_balance(nf, "total_debt") is not None:
        total_debt = _latest_balance(nf, "total_debt")

    net_cash = None
    if cash_and_sti is not None and total_debt is not None:
        net_cash = cash_and_sti - total_debt

    assets = _latest_balance(nf, "assets")
    equity = _latest_balance(nf, "equity")
    goodwill = _latest_balance(nf, "goodwill") or 0.0
    intang = _latest_balance(nf, "intangibles") or 0.0
    goodwill_intang: float | None = None
    if _latest_balance(nf, "goodwill") is not None or _latest_balance(nf, "intangibles") is not None:
        goodwill_intang = goodwill + intang

    current_assets = _latest_balance(nf, "assets_current")
    current_liab = _latest_balance(nf, "liabilities_current")
    liabilities = most_recent_total_liabilities(nf)
    if equity is None and assets is not None and liabilities is not None:
        equity = assets - liabilities
    inventory = _latest_balance(nf, "inventory") or 0.0

    as_of_fact = most_recent_balance(nf, "assets")
    as_of = as_of_fact.end if as_of_fact else None

    shares = shares_outstanding
    if shares is None:
        pit = nf.point_in_time.get("shares_outstanding") or []
        shares = pit[-1].value if pit else None
    if shares is None and ttm.shares_diluted:
        shares = ttm.shares_diluted

    market_cap = market_cap_override
    if market_cap is None and price is not None and shares is not None:
        market_cap = price * shares
    ncav = None
    if current_assets is not None and liabilities is not None:
        ncav = current_assets - liabilities
    ncav_to_market_cap = _safe_div(ncav, market_cap)
    enterprise_value = None
    if market_cap is not None and total_debt is not None and cash_and_sti is not None:
        enterprise_value = market_cap + total_debt - cash_and_sti
    elif market_cap is not None and net_cash is not None:
        enterprise_value = market_cap - net_cash

    # Valuation ratios
    pe = _safe_div(market_cap, ttm.net_income) if ttm.net_income and ttm.net_income > 0 else None
    peg: float | None = None
    # Use 3y EPS CAGR as growth for PEG (annualized, expressed in %).
    if len(annual) >= 4:
        eps_series = [r.eps_diluted for r in annual if r.eps_diluted is not None]
        if len(eps_series) >= 4:
            g = _cagr(eps_series[-4], eps_series[-1], 3)
            if g is not None and g > 0 and pe is not None:
                peg = pe / (g * 100)

    p_fcf = _safe_div(market_cap, ttm.fcf) if ttm.fcf and ttm.fcf > 0 else None
    p_book = _safe_div(market_cap, equity)
    p_sales = _safe_div(market_cap, ttm.revenue)
    ev_ebitda = _safe_div(enterprise_value, ttm.ebitda)
    ev_ebit = _safe_div(enterprise_value, ttm.operating_income)
    ev_fcf = _safe_div(enterprise_value, ttm.fcf)
    ev_sales = _safe_div(enterprise_value, ttm.revenue)

    earn_yield = _safe_div(ttm.net_income, market_cap)
    fcf_yield = _safe_div(ttm.fcf, market_cap)

    # Owner earnings (TTM) ≈ CFO − min(Capex, D&A), same maintenance proxy as
    # quality.owner_earnings(). If the parts are missing, fall back to TTM FCF.
    owner_earnings_ttm: float | None = None
    if ttm.cfo is not None and ttm.capex is not None and ttm.da is not None:
        maint = min(ttm.capex, ttm.da)
        owner_earnings_ttm = ttm.cfo - maint
    elif ttm.fcf is not None:
        owner_earnings_ttm = ttm.fcf
    owner_earnings_yield = _safe_div(owner_earnings_ttm, market_cap)

    # Dividends
    dps_series = nf.annual.get("dps", [])
    fiscal_dps = dps_series[-1].value if dps_series else None
    annual_dps = ttm_dividend_dps if ttm_dividend_dps is not None else fiscal_dps
    div_yield = (
        _safe_div(annual_dps, price)
        if annual_dps is not None and price is not None and price > 0
        else None
    )
    payout_ratio = (
        _safe_div(annual_dps, ttm.eps_diluted)
        if annual_dps is not None
        else None
    )
    dividend_yield_basis = "ttm_cash_365d" if ttm_dividend_dps is not None else None

    valuation = ValuationRatios(
        price=price,
        market_cap=market_cap,
        enterprise_value=enterprise_value,
        net_cash=net_cash,
        shares_outstanding=shares,
        pe_ttm=pe,
        peg=peg,
        p_fcf=p_fcf,
        p_book=p_book,
        p_sales=p_sales,
        ev_ebitda=ev_ebitda,
        ev_ebit=ev_ebit,
        ev_fcf=ev_fcf,
        ev_sales=ev_sales,
        earnings_yield=earn_yield,
        owner_earnings_yield=owner_earnings_yield,
        fcf_yield=fcf_yield,
        dividend_yield=div_yield,
    )

    margins = MarginRatios(
        gross=_safe_div(ttm.gross_profit, ttm.revenue),
        ebitda=_safe_div(ttm.ebitda, ttm.revenue),
        ebit=_safe_div(ttm.operating_income, ttm.revenue),
        net=_safe_div(ttm.net_income, ttm.revenue),
        fcf=_safe_div(ttm.fcf, ttm.revenue),
    )

    # Returns on capital.
    # ROIC = NOPAT / invested capital.  Use TTM EBIT*(1-tax) where tax rate is
    # the TTM effective rate if available, else 21% (statutory US rate).
    tax_rate = 0.21
    latest = annual[-1] if annual else None
    if latest:
        pretax = latest_annual_value(nf, "pretax_income")
        tax = latest_annual_value(nf, "tax_expense")
        if pretax and tax is not None and pretax > 0:
            tax_rate = max(0.0, min(0.4, tax / pretax))
    nopat = ttm.operating_income * (1 - tax_rate) if ttm.operating_income is not None else None
    average_equity = _average_balance(nf, "equity")
    average_assets = _average_balance(nf, "assets")
    average_liabilities = _average_balance(nf, "liabilities")
    if average_equity is None and average_assets is not None and average_liabilities is not None:
        average_equity = average_assets - average_liabilities
    average_current_liab = _average_balance(nf, "liabilities_current")
    average_short_debt = _average_balance(nf, "short_term_debt")
    average_long_debt = _average_balance(nf, "long_term_debt")
    average_lease_debt = _average_balance(nf, "operating_lease_liability")
    average_cash = _average_balance(nf, "cash")
    average_sti = _average_balance(nf, "short_term_investments")

    average_debt = None
    if any(v is not None for v in (average_short_debt, average_long_debt, average_lease_debt)):
        average_debt = (
            (average_short_debt or 0.0)
            + (average_long_debt or 0.0)
            + (average_lease_debt or 0.0)
        )

    invested_capital = None
    if average_equity is not None:
        invested_capital = average_equity + (average_debt or 0.0)
    roic = _safe_div(nopat, invested_capital)

    # "Return on Capital" used by comparable screeners is an operating return:
    # EBIT / average net invested capital. Financial companies generally do not
    # report operating income, so use net income / average equity plus debt.
    average_net_invested = None
    if invested_capital is not None:
        average_net_invested = invested_capital - (average_cash or 0.0) - (average_sti or 0.0)

    roce = None
    lender_balance_sheet = (
        average_debt is not None
        and average_equity is not None
        and average_debt > average_equity * 0.3
    )
    pretax_income = _flow_value(nf, "pretax_income")
    equity_return = _safe_div(ttm.net_income, average_equity)
    if ttm.operating_income is not None:
        if average_net_invested and average_net_invested > 0:
            roce = _safe_div(ttm.operating_income, average_net_invested)
        elif average_equity and average_equity > 0:
            roce = _safe_div(ttm.operating_income, average_equity)
        if lender_balance_sheet and equity_return is not None:
            roce = max(roce or equity_return, equity_return)
    elif lender_balance_sheet and average_equity and average_equity > 0:
        if pretax_income is not None:
            roce = _safe_div(pretax_income, average_equity)
        elif ttm.net_income is not None:
            roce = _safe_div(ttm.net_income / (1 - tax_rate), average_equity)
    elif invested_capital and invested_capital > 0:
        roce = _safe_div(ttm.net_income, invested_capital)
    elif average_assets is not None and average_current_liab is not None:
        fallback_capital = average_assets - average_current_liab
        if fallback_capital > 0:
            roce = _safe_div(ttm.operating_income or ttm.net_income, fallback_capital)
    roe = _safe_div(ttm.net_income, average_equity)
    roa = _safe_div(ttm.net_income, average_assets)
    asset_turnover = _safe_div(ttm.revenue, assets)

    returns = ReturnRatios(
        roic=roic,
        roce=roce,
        roe=roe,
        roa=roa,
        asset_turnover=asset_turnover,
    )

    # Quality
    quality = QualityRatios(
        fcf_to_ni=_safe_div(ttm.fcf, ttm.net_income),
        sbc_to_ni=_safe_div(ttm.sbc, ttm.net_income),
        sbc_to_revenue=_safe_div(ttm.sbc, ttm.revenue),
        capex_to_da=_safe_div(ttm.capex, ttm.da),
    )

    # Growth (CAGR)
    def _series(field: str) -> list[float]:
        return [getattr(r, field) for r in annual if getattr(r, field) is not None]

    rev_series = _series("revenue")
    # Compute EPS from net income / diluted shares (both on a split-adjusted basis).
    # Using reported EPS directly is unreliable across splits (older periods
    # that drop out of the 3-yr comparative window may be on an unadjusted basis).
    eps_series: list[float] = []
    for r in annual:
        if r.net_income is not None and r.shares_diluted and r.shares_diluted > 0:
            eps_series.append(r.net_income / r.shares_diluted)
    fcf_series = _series("fcf")
    fcf_positive_yoy_years = None
    recent_fcf = fcf_series[-5:]
    if len(recent_fcf) >= 2:
        fcf_positive_yoy_years = sum(
            1 for prev, curr in zip(recent_fcf, recent_fcf[1:]) if curr > prev
        )
    # Derive DPS from dividends-paid / split-adjusted shares (same reason as EPS).
    # When SEC omits cash dividend tags (common for some large filers), fall back to
    # Yahoo annual dividend sums per fiscal period end (see yfinance adapter).
    div_series: list[float] = []
    divpaid_map = {f.end: f.value for f in nf.annual.get("dividends_paid", [])}
    fy_div = fy_dividend_dps or {}
    for r in annual:
        dps: float | None = None
        dp = divpaid_map.get(r.end)
        if dp is not None and r.shares_diluted and r.shares_diluted > 0:
            dps = dp / r.shares_diluted
        elif r.end in fy_div and fy_div[r.end] > 0:
            dps = fy_div[r.end]
        if dps is not None and dps > 0:
            div_series.append(dps)

    mktcap_series: list[float] = []
    if fy_end_adj_close:
        for r in annual:
            px = fy_end_adj_close.get(r.end)
            if px is not None and r.shares_diluted and r.shares_diluted > 0:
                mktcap_series.append(px * r.shares_diluted)

    liab_series = [r.total_liabilities for r in annual if r.total_liabilities is not None]
    shares_series = [r.shares_diluted for r in annual if r.shares_diluted is not None]

    rv = _cagrs_1_through_5(rev_series)
    ev = _cagrs_1_through_5(eps_series)
    fv = _cagrs_1_through_5(fcf_series)
    dv = _cagrs_1_through_5(div_series)
    mv = _cagrs_1_through_5(mktcap_series)
    lv = _cagrs_1_through_5(liab_series)
    sv = _cagrs_1_through_5(shares_series)

    growth = GrowthRatios(
        revenue_1y=rv[0],
        revenue_2y=rv[1],
        revenue_3y=rv[2],
        revenue_4y=rv[3],
        revenue_5y=rv[4],
        eps_1y=ev[0],
        eps_2y=ev[1],
        eps_3y=ev[2],
        eps_4y=ev[3],
        eps_5y=ev[4],
        fcf_1y=fv[0],
        fcf_2y=fv[1],
        fcf_3y=fv[2],
        fcf_4y=fv[3],
        fcf_5y=fv[4],
        dividend_1y=dv[0],
        dividend_2y=dv[1],
        dividend_3y=dv[2],
        dividend_4y=dv[3],
        dividend_5y=dv[4],
        market_cap_1y=mv[0],
        market_cap_2y=mv[1],
        market_cap_3y=mv[2],
        market_cap_4y=mv[3],
        market_cap_5y=mv[4],
        total_liabilities_1y=lv[0],
        total_liabilities_2y=lv[1],
        total_liabilities_3y=lv[2],
        total_liabilities_4y=lv[3],
        total_liabilities_5y=lv[4],
        shares_out_1y=sv[0],
        shares_out_2y=sv[1],
        shares_out_3y=sv[2],
        shares_out_4y=sv[3],
        shares_out_5y=sv[4],
        revenue_yoy=_yoy(rev_series[-1], rev_series[-2]) if len(rev_series) >= 2 else None,
        fcf_positive_yoy_years=fcf_positive_yoy_years,
    )

    # Leverage
    interest_exp = ttm_value(nf, "interest_expense") or latest_annual_value(nf, "interest_expense")
    d_to_e = _safe_div(total_debt, equity)
    net_debt = -net_cash if net_cash is not None else None
    nd_ebitda = None
    if net_debt is not None:
        nd_ebitda = 0.0 if net_debt <= 0 else _safe_div(net_debt, ttm.ebitda)
    int_cov = _safe_div(ttm.operating_income, interest_exp) if interest_exp and interest_exp > 0 else None
    current_ratio = _safe_div(current_assets, current_liab)
    quick_assets = None
    if current_assets is not None:
        quick_assets = current_assets - inventory
    quick_ratio = _safe_div(quick_assets, current_liab)

    tangible_book = None
    if equity is not None and shares and goodwill_intang is not None:
        tangible_book = (equity - goodwill_intang) / shares

    bs = BalanceSheetSnapshot(
        as_of=as_of,
        cash_and_st_invest=cash_and_sti,
        total_debt=total_debt,
        net_cash=net_cash,
        total_assets=assets,
        current_assets=current_assets,
        current_liabilities=current_liab,
        total_liabilities=liabilities,
        total_equity=equity,
        net_current_asset_value=ncav,
        ncav_to_market_cap=ncav_to_market_cap,
        goodwill_and_intangibles=goodwill_intang,
        tangible_book_per_share=tangible_book,
        debt_to_equity=d_to_e,
        net_debt_to_ebitda=nd_ebitda,
        interest_coverage=int_cov,
        current_ratio=current_ratio,
        quick_ratio=quick_ratio,
    )

    # Capital allocation (last fiscal year)
    cap_alloc = CapitalAllocation(
        fiscal_year=latest.fy if latest else None,
        capex=latest.capex if latest else None,
        capex_to_revenue=_safe_div(latest.capex, latest.revenue) if latest else None,
        sbc=latest.sbc if latest else None,
        dividends_paid=latest.dividends_paid if latest else None,
        buybacks=latest.buybacks if latest else None,
        total_returned=((latest.dividends_paid or 0) + (latest.buybacks or 0)) if latest else None,
        shareholder_yield=(
            _safe_div((latest.dividends_paid or 0) + (latest.buybacks or 0), market_cap)
            if latest and market_cap else None
        ),
    )

    dividends = DividendInfo(
        annual_dps=annual_dps,
        yield_=div_yield,
        payout_ratio=payout_ratio,
        yield_basis=dividend_yield_basis,
    )

    return {
        "valuation": valuation.__dict__,
        "margins": margins.__dict__,
        "returns": returns.__dict__,
        "quality": quality.__dict__,
        "growth": growth.__dict__,
        "balance_sheet": bs.__dict__,
        "capital_allocation": cap_alloc.__dict__,
        "dividends": dividends.__dict__,
        "ttm": ttm.__dict__,
        "annual": [row.__dict__ for row in annual],
        "quarterly": [row.__dict__ for row in quarterly],
        "fifty_two_week": {
            "low": fifty_two_week[0] if fifty_two_week else None,
            "high": fifty_two_week[1] if fifty_two_week else None,
        },
    }
