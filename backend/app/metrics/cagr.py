"""Windowed growth and share-count fields for screener rows.

The screener's year-selectable CAGR filters compare against ``<metric>_cagr_<n>``
fields (n = 1..10) on each row. Both the SEC path (``routes.screener._row_for``)
and the Yahoo/international path (``sources.yf_international.intl_row_from_payload``)
build these from their annual history via :func:`cagr_row_fields`, so the same
filter works identically across every market.
"""
from __future__ import annotations

import math
from typing import Any

CAGR_METRICS = ("revenue", "eps", "fcf", "ebitda")
CAGR_MAX_YEARS = 10
SHARE_BUYBACK_MAX_YEARS = 5


def _safe_div(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den == 0:
        return None
    return num / den


def cagr_ratio(start: float | None, end: float | None, years: int) -> float | None:
    if start is None or end is None or years <= 0 or start <= 0 or end <= 0:
        return None
    return (end / start) ** (1.0 / years) - 1.0


def cagr_over(series: list[float], n: int) -> float | None:
    if len(series) < n + 1:
        return None
    return cagr_ratio(series[-(n + 1)], series[-1], n)


def share_buyback_over(series: list[float], n: int) -> float | None:
    """Cumulative shares retired over N years; dilution is negative."""
    if len(series) < n + 1:
        return None
    start = series[-(n + 1)]
    end = series[-1]
    if start <= 0 or end <= 0:
        return None
    return (start - end) / start


def share_buyback_from_cagr(rate: float | None, years: int) -> float | None:
    """Convert split-adjusted share CAGR into cumulative shares retired."""
    if rate is None or years <= 0 or rate <= -1:
        return None
    return 1.0 - (1.0 + rate) ** years


def _annual_series(annual: list[dict[str, Any]], field: str) -> list[float]:
    return [r[field] for r in annual if r.get(field) is not None]


def _eps_annual_series(annual: list[dict[str, Any]]) -> list[float]:
    # EPS from net income / diluted shares (split-adjusted), matching ratios.py.
    out: list[float] = []
    for r in annual:
        ni = r.get("net_income")
        sh = r.get("shares_diluted")
        if ni is not None and sh:
            out.append(ni / sh)
    return out


def cagr_row_fields(annual: list[dict[str, Any]]) -> dict[str, float | None]:
    """All revenue/eps/fcf/ebitda CAGRs for windows 1..10 from annual history.

    ``annual`` is the list of annual statement rows (dicts) shared by the SEC
    ``compute_all`` output and the international payload's ``metrics.annual``.
    """
    series_by_metric = {
        "revenue": _annual_series(annual, "revenue"),
        "eps": _eps_annual_series(annual),
        "fcf": _annual_series(annual, "fcf"),
        "ebitda": _annual_series(annual, "ebitda"),
    }
    out: dict[str, float | None] = {}
    for metric, series in series_by_metric.items():
        for n in range(1, CAGR_MAX_YEARS + 1):
            out[f"{metric}_cagr_{n}"] = cagr_over(series, n)
    shares = _annual_series(annual, "shares_diluted")
    for n in range(1, SHARE_BUYBACK_MAX_YEARS + 1):
        out[f"share_buyback_{n}"] = share_buyback_over(shares, n)
    return out


def graham_metrics(
    m: dict[str, Any], price: float | None
) -> tuple[float | None, float | None]:
    """Graham number = sqrt(22.5 · EPS · book-value-per-share); plus price/graham."""
    eps = (m.get("ttm") or {}).get("eps_diluted")
    equity = (m.get("balance_sheet") or {}).get("total_equity")
    shares = (m.get("valuation") or {}).get("shares_outstanding")
    if eps is None or equity is None or not shares:
        return None, None
    bvps = equity / shares
    if eps <= 0 or bvps <= 0:
        return None, None
    graham = math.sqrt(22.5 * eps * bvps)
    price_to_graham = (price / graham) if (price and graham) else None
    return graham, price_to_graham


def derivable_row_fields(m: dict[str, Any], price: float | None) -> dict[str, float | None]:
    """Metrics that ``compute_all`` produces but the flat row didn't originally carry.

    Shared by the SEC and Yahoo screener-row builders so the full filter set
    (P/S, EV/Sales, EV/FCF, EBITDA margin, ROCE, asset turnover, leverage and
    liquidity ratios, dividend yield / payout, revenue YoY, Graham, and the
    windowed CAGRs) works identically on every market.
    """
    val = m.get("valuation") or {}
    margins = m.get("margins") or {}
    returns = m.get("returns") or {}
    bs = m.get("balance_sheet") or {}
    growth = m.get("growth") or {}
    dividends = m.get("dividends") or {}
    ttm = m.get("ttm") or {}
    capital_allocation = m.get("capital_allocation") or {}
    annual = m.get("annual") or []
    latest_annual = annual[-1] if annual else {}
    total_debt = bs.get("total_debt")
    total_assets = bs.get("total_assets")
    current_assets = bs.get("current_assets")
    current_liabilities = bs.get("current_liabilities")
    if (
        current_liabilities is None
        and current_assets is not None
        and bs.get("current_ratio") not in (None, 0)
    ):
        current_liabilities = current_assets / bs["current_ratio"]
    total_liabilities = bs.get("total_liabilities")
    total_equity = bs.get("total_equity")
    shares = val.get("shares_outstanding")
    enterprise_value = val.get("enterprise_value")
    net_cash = val.get("net_cash")
    market_cap = val.get("market_cap")
    fcf = ttm.get("fcf")
    cfo = ttm.get("cfo")
    net_income = ttm.get("net_income")
    ebitda = ttm.get("ebitda")
    goodwill_and_intangibles = bs.get("goodwill_and_intangibles")
    debt_to_assets = (
        total_debt / total_assets if total_debt is not None and total_assets else None
    )
    net_debt = -net_cash if net_cash is not None else None
    tangible_book_value = (
        total_equity - goodwill_and_intangibles
        if total_equity is not None and goodwill_and_intangibles is not None
        else None
    )
    graham, price_to_graham = graham_metrics(m, price)
    extra: dict[str, Any] = {
        "enterprise_value": enterprise_value,
        "shares_outstanding": shares,
        "p_sales": val.get("p_sales"),
        "p_ocf": _safe_div(market_cap, cfo),
        "price_to_ebitda": _safe_div(market_cap, ebitda),
        "price_to_tangible_book": _safe_div(price, bs.get("tangible_book_per_share")),
        "ev_sales": val.get("ev_sales"),
        "ev_earnings": _safe_div(enterprise_value, net_income),
        "ev_fcf": val.get("ev_fcf"),
        "fcf_ev_yield": _safe_div(fcf, enterprise_value),
        "dividend_yield": (
            val.get("dividend_yield")
            if val.get("dividend_yield") is not None
            else dividends.get("yield_")
        ),
        "dividend_yield_basis": dividends.get("yield_basis"),
        "owner_earnings_yield": val.get("owner_earnings_yield"),
        "ebitda_margin": margins.get("ebitda"),
        "roce": returns.get("roce"),
        "asset_turnover": returns.get("asset_turnover"),
        "sbc_to_revenue": (m.get("quality") or {}).get("sbc_to_revenue"),
        "debt_to_equity": bs.get("debt_to_equity"),
        "debt_to_assets": debt_to_assets,
        "debt_to_fcf": _safe_div(total_debt, fcf),
        "net_debt_to_equity": _safe_div(net_debt, total_equity),
        "net_debt_to_ebitda": bs.get("net_debt_to_ebitda"),
        "net_debt_to_fcf": _safe_div(net_debt, fcf),
        "interest_coverage": bs.get("interest_coverage"),
        "current_ratio": bs.get("current_ratio"),
        "quick_ratio": bs.get("quick_ratio"),
        "payout_ratio": dividends.get("payout_ratio"),
        "dividend_per_share": dividends.get("annual_dps"),
        "shareholder_yield": capital_allocation.get("shareholder_yield"),
        "revenue_yoy": growth.get("revenue_yoy"),
        "shares_change_yoy": growth.get("shares_out_1y"),
        "revenue": ttm.get("revenue"),
        "gross_profit": ttm.get("gross_profit"),
        "operating_income": ttm.get("operating_income"),
        "net_income": net_income,
        "eps_diluted": ttm.get("eps_diluted"),
        "ebitda": ebitda,
        "operating_cash_flow": cfo,
        "depreciation_amortization": ttm.get("da"),
        "capital_expenditures": ttm.get("capex"),
        "free_cash_flow": fcf,
        "fcf_per_share": _safe_div(fcf, shares),
        "stock_based_compensation": ttm.get("sbc"),
        "research_development": ttm.get("rnd"),
        "total_cash": bs.get("cash_and_st_invest"),
        "total_debt": total_debt,
        "cash_to_market_cap": _safe_div(bs.get("cash_and_st_invest"), market_cap),
        "total_assets": total_assets,
        "total_equity": total_equity,
        "book_value_per_share": _safe_div(total_equity, shares),
        "tangible_book_value": tangible_book_value,
        "tangible_book_per_share": bs.get("tangible_book_per_share"),
        "goodwill_and_intangibles": goodwill_and_intangibles,
        "current_assets": current_assets,
        "current_liabilities": current_liabilities,
        "long_term_assets": (
            total_assets - current_assets
            if total_assets is not None and current_assets is not None
            else None
        ),
        "long_term_liabilities": (
            total_liabilities - current_liabilities
            if total_liabilities is not None and current_liabilities is not None
            else None
        ),
        "total_liabilities": total_liabilities,
        "working_capital": (
            current_assets - current_liabilities
            if current_assets is not None and current_liabilities is not None
            else None
        ),
        "property_plant_equipment": latest_annual.get("ppe"),
        "graham_number": graham,
        "price_to_graham": price_to_graham,
    }
    windowed = cagr_row_fields(m.get("annual") or [])
    # ``growth.shares_out_*`` is the canonical split-adjusted series used by
    # the sheet. Prefer it so reverse splits cannot turn dilution into a
    # fictitious buyback when an older cached annual row is unadjusted.
    for years in range(1, SHARE_BUYBACK_MAX_YEARS + 1):
        canonical = share_buyback_from_cagr(
            growth.get(f"shares_out_{years}y"),
            years,
        )
        if canonical is not None:
            windowed[f"share_buyback_{years}"] = canonical
    extra.update(windowed)
    return extra
