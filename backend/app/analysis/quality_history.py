"""Historical quality + valuation trends from unified annual statement rows.

Used for SEC (10y) and Yahoo international (5y) tear sheets.
"""
from __future__ import annotations

from statistics import mean, pstdev
from typing import Any

from .quality import Trend, _clip, _score_to_grade


def _row_get(row: Any, key: str) -> Any:
    if isinstance(row, dict):
        return row.get(key)
    return getattr(row, key, None)


def _empty_trend(label: str) -> dict[str, Any]:
    return {
        "label": label,
        "values": [],
        "mean": None,
        "median": None,
        "stdev": None,
        "min_": None,
        "max_": None,
    }


def trend_from_series(series: list[tuple[int, float]], label: str) -> dict[str, Any]:
    if not series:
        return _empty_trend(label)
    nums = [v for _, v in series]
    return Trend(
        label=label,
        values=[{"fy": fy, "value": v} for fy, v in series],
        mean=mean(nums) if nums else None,
        median=sorted(nums)[len(nums) // 2] if nums else None,
        stdev=pstdev(nums) if len(nums) > 1 else None,
        min_=min(nums) if nums else None,
        max_=max(nums) if nums else None,
    ).__dict__


def _sorted_annual(annual: list[Any], years: int) -> list[Any]:
    rows = [r for r in annual if _row_get(r, "fy") is not None]
    rows.sort(key=lambda r: int(_row_get(r, "fy")))
    return rows[-years:] if years > 0 else rows


def _gross_margin_series(rows: list[Any]) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    for r in rows:
        fy = int(_row_get(r, "fy"))
        rev = _row_get(r, "revenue")
        gp = _row_get(r, "gross_profit")
        cogs = _row_get(r, "cost_of_revenue")
        if rev in (None, 0):
            continue
        if gp is not None:
            out.append((fy, gp / rev))
        elif cogs is not None:
            out.append((fy, (rev - cogs) / rev))
    return out


def _margin_series(rows: list[Any], kind: str) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    for r in rows:
        fy = int(_row_get(r, "fy"))
        rev = _row_get(r, "revenue")
        if rev in (None, 0):
            continue
        if kind == "ebit":
            ebit = _row_get(r, "operating_income")
            if ebit is not None:
                out.append((fy, ebit / rev))
        elif kind == "fcf":
            fcf = _row_get(r, "fcf")
            if fcf is not None:
                out.append((fy, fcf / rev))
    return out


def _roic_series(rows: list[Any], tax_rate: float = 0.21) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    for r in rows:
        fy = int(_row_get(r, "fy"))
        ebit = _row_get(r, "operating_income")
        equity = _row_get(r, "equity")
        std = _row_get(r, "short_term_debt") or 0.0
        ltd = _row_get(r, "long_term_debt") or 0.0
        if ebit is None or equity is None:
            continue
        debt = (std or 0.0) + (ltd or 0.0)
        invested = equity + debt
        if invested <= 0:
            continue
        nopat = ebit * (1 - tax_rate)
        out.append((fy, nopat / invested))
    return out


def _fcf_series(rows: list[Any]) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    for r in rows:
        fcf = _row_get(r, "fcf")
        if fcf is not None:
            out.append((int(_row_get(r, "fy")), fcf))
    return out


def _owner_earnings_series(rows: list[Any]) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    for r in rows:
        fy = int(_row_get(r, "fy"))
        cfo = _row_get(r, "cfo")
        capex = _row_get(r, "capex")
        da = _row_get(r, "da")
        if cfo is None or capex is None:
            continue
        cap_abs = abs(float(capex))
        maint = min(cap_abs, da) if da is not None else cap_abs
        out.append((fy, cfo - maint))
    return out


def _reinvestment_series(rows: list[Any]) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    for r in rows:
        cfo = _row_get(r, "cfo")
        capex = _row_get(r, "capex")
        if cfo not in (None, 0) and capex is not None:
            out.append((int(_row_get(r, "fy")), abs(float(capex)) / cfo))
    return out


def _shares_series(rows: list[Any]) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    for r in rows:
        sh = _row_get(r, "shares_diluted")
        if sh is not None and sh > 0:
            out.append((int(_row_get(r, "fy")), sh))
    return out


def _eps_series(rows: list[Any]) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    for r in rows:
        eps = _row_get(r, "eps_diluted")
        ni = _row_get(r, "net_income")
        sh = _row_get(r, "shares_diluted")
        if eps is not None:
            out.append((int(_row_get(r, "fy")), eps))
        elif ni is not None and sh and sh > 0:
            out.append((int(_row_get(r, "fy")), ni / sh))
    return out


def capital_allocation_from_rows(rows: list[Any]) -> dict[str, Any]:
    fcf_by_fy: dict[int, float] = {}
    for r in rows:
        fcf = _row_get(r, "fcf")
        if fcf is not None:
            fcf_by_fy[int(_row_get(r, "fy"))] = fcf

    fcf_total = sum(v for v in fcf_by_fy.values() if v > 0) or 1.0
    returned = 0.0
    for r in rows:
        fy = int(_row_get(r, "fy"))
        if fy not in fcf_by_fy:
            continue
        bb = _row_get(r, "buybacks") or 0.0
        div = _row_get(r, "dividends_paid") or 0.0
        returned += abs(bb) + abs(div)

    payout_of_fcf = returned / fcf_total if fcf_by_fy else None

    sh_items = _shares_series(rows)
    dilution_pct = None
    if len(sh_items) >= 2:
        first = sh_items[0][1]
        last = sh_items[-1][1]
        span = sh_items[-1][0] - sh_items[0][0]
        if first > 0 and last > 0 and span > 0:
            dilution_pct = (last / first) ** (1 / span) - 1

    score = 50.0
    notes: list[str] = []
    if payout_of_fcf is not None:
        if 0.4 <= payout_of_fcf <= 1.1:
            score += 20
            notes.append("Returns ~all FCF to shareholders via buybacks + dividends.")
        elif payout_of_fcf > 1.3:
            score -= 15
            notes.append("Returning more than FCF (using debt or cash pile).")
        elif payout_of_fcf < 0.1:
            score -= 5
            notes.append("Retaining nearly all FCF — depends on reinvestment quality.")
    if dilution_pct is not None:
        if dilution_pct < -0.01:
            score += 20
            notes.append(f"Net buyback of {dilution_pct * 100:.1f}%/yr over period.")
        elif dilution_pct > 0.02:
            score -= 20
            notes.append(f"Dilution of {dilution_pct * 100:.1f}%/yr — owners getting a smaller slice.")
    score = _clip(score)
    return {
        "score": round(score, 1),
        "grade": _score_to_grade(score),
        "notes": notes or ["Insufficient data to grade capital allocation."],
        "dilution_annualized": dilution_pct,
        "payout_of_fcf": payout_of_fcf,
    }


def resilience_from_rows(rows: list[Any]) -> dict[str, Any]:
    eps_map = {fy: v for fy, v in _eps_series(rows)}
    fcf_map = {fy: v for fy, v in _fcf_series(rows)}

    def down_years(series: dict[int, float]) -> int:
        years = sorted(series)
        return sum(1 for i in range(1, len(years)) if series[years[i]] < series[years[i - 1]])

    def max_dd(series: dict[int, float]) -> float | None:
        values = [series[y] for y in sorted(series)]
        if not values:
            return None
        peak = values[0]
        worst = 0.0
        for v in values:
            if v > peak:
                peak = v
            if peak:
                dd = (v - peak) / abs(peak)
                worst = min(worst, dd)
        return worst

    eps_dd = max_dd(eps_map)
    fcf_dd = max_dd(fcf_map)
    eps_down = down_years(eps_map)
    fcf_down = down_years(fcf_map)

    score = 50.0
    if eps_dd is not None:
        score += _clip(40 * (1 + eps_dd))
        score -= 20
    if fcf_down:
        score -= _clip(5 * fcf_down, 0, 25)
    score = _clip(score)
    return {
        "score": round(score, 1),
        "grade": _score_to_grade(score),
        "eps_down_years": eps_down,
        "fcf_down_years": fcf_down,
        "eps_max_drawdown": eps_dd,
        "fcf_max_drawdown": fcf_dd,
    }


def valuation_trends_from_annual_rows(
    annual: list[Any],
    fy_end_adj_close: dict[str, float] | None,
    *,
    years: int,
) -> dict[str, Any]:
    rows = _sorted_annual(annual, years)
    prices = fy_end_adj_close or {}
    pe_s: list[tuple[int, float]] = []
    pb_s: list[tuple[int, float]] = []
    pfcf_s: list[tuple[int, float]] = []
    fcf_y_s: list[tuple[int, float]] = []

    for r in rows:
        fy = int(_row_get(r, "fy"))
        end = _row_get(r, "end")
        px = prices.get(end) if end else None
        sh = _row_get(r, "shares_diluted")
        ni = _row_get(r, "net_income")
        eq = _row_get(r, "equity")
        fcf = _row_get(r, "fcf")
        if px is None or not sh or sh <= 0:
            continue
        mcap = px * sh
        if ni is not None and ni > 0:
            pe_s.append((fy, mcap / ni))
        if eq is not None and eq > 0:
            pb_s.append((fy, mcap / eq))
        if fcf is not None and fcf > 0:
            pfcf_s.append((fy, mcap / fcf))
            fcf_y_s.append((fy, fcf / mcap))

    return {
        "pe_trend": trend_from_series(pe_s, "P/E"),
        "pb_trend": trend_from_series(pb_s, "P/B"),
        "p_fcf_trend": trend_from_series(pfcf_s, "P/FCF"),
        "fcf_yield_trend": trend_from_series(fcf_y_s, "FCF Yield"),
    }


def quality_from_annual_rows(
    annual: list[Any],
    *,
    years: int,
    tax_rate: float = 0.21,
) -> dict[str, Any]:
    """Operational trends from annual rows."""
    rows = _sorted_annual(annual, years)
    return {
        "roic_trend": trend_from_series(_roic_series(rows, tax_rate), "ROIC"),
        "gross_margin_trend": trend_from_series(_gross_margin_series(rows), "Gross Margin"),
        "ebit_margin_trend": trend_from_series(_margin_series(rows, "ebit"), "EBIT Margin"),
        "fcf_margin_trend": trend_from_series(_margin_series(rows, "fcf"), "FCF Margin"),
        "fcf_trend": trend_from_series(_fcf_series(rows), "Free Cash Flow"),
        "owner_earnings_trend": trend_from_series(_owner_earnings_series(rows), "Owner Earnings"),
        "reinvestment_rate_trend": trend_from_series(_reinvestment_series(rows), "Reinvestment Rate"),
        "dilution_trend": trend_from_series(_shares_series(rows), "Diluted Shares"),
    }
