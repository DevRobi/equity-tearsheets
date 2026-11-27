"""Li Lu / Buffett / Munger lens.

Returns a structured "quality" view that complements the raw ratios:

  * ROIC trend (10y) with mean and stability
  * FCF consistency (positive FCF years, CFO-to-net income stability)
  * Dilution (shares out trend)
  * Owner earnings approximation (CFO - maintenance capex proxy)
  * Capital allocation grade (buyback price intelligence, dividend growth)
  * Resilience (recession / downturn drawdowns in EPS & FCF)
  * Moat score (heuristic composite, labelled as such)

Every score is explicitly a heuristic - never a recommendation.  The UI must
label these scores as heuristics.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import mean, pstdev
from typing import Any

from ..sources.sec import NormalizedFacts, latest_annual_value


@dataclass
class Trend:
    label: str
    values: list[dict[str, Any]]   # [{fy, value}]
    mean: float | None
    median: float | None
    stdev: float | None
    min_: float | None
    max_: float | None


def _annual_map(nf: NormalizedFacts, canonical: str) -> dict[int, float]:
    return {f.fy: f.value for f in nf.annual.get(canonical, []) if f.fy is not None}


def _trend_from(values: list[tuple[int, float]], label: str) -> Trend:
    nums = [v for _, v in values]
    return Trend(
        label=label,
        values=[{"fy": fy, "value": v} for fy, v in values],
        mean=mean(nums) if nums else None,
        median=sorted(nums)[len(nums) // 2] if nums else None,
        stdev=pstdev(nums) if len(nums) > 1 else None,
        min_=min(nums) if nums else None,
        max_=max(nums) if nums else None,
    )


def roic_trend(nf: NormalizedFacts, tax_rate: float = 0.21, *, years: int = 10) -> Trend:
    """ROIC = NOPAT / (Equity + Total Debt) computed annually from SEC facts."""
    ebit = _annual_map(nf, "operating_income")
    equity = _annual_map(nf, "equity")
    std = _annual_map(nf, "short_term_debt")
    ltd = _annual_map(nf, "long_term_debt")
    out: list[tuple[int, float]] = []
    for fy in sorted(ebit.keys()):
        if fy not in equity:
            continue
        debt = (std.get(fy, 0.0) or 0.0) + (ltd.get(fy, 0.0) or 0.0)
        invested = equity[fy] + debt
        if invested <= 0:
            continue
        nopat = ebit[fy] * (1 - tax_rate)
        out.append((fy, nopat / invested))
    return _trend_from(out[-years:], "ROIC")


def margin_trend(nf: NormalizedFacts, kind: str = "gross", *, years: int = 10) -> Trend:
    rev = _annual_map(nf, "revenue")
    if kind == "gross":
        gp = _annual_map(nf, "gross_profit")
        cogs = _annual_map(nf, "cost_of_revenue")
        series: list[tuple[int, float]] = []
        for fy in sorted(rev):
            if fy in gp:
                series.append((fy, gp[fy] / rev[fy]))
            elif fy in cogs:
                series.append((fy, (rev[fy] - cogs[fy]) / rev[fy]))
        return _trend_from(series[-years:], "Gross Margin")
    if kind == "ebit":
        ebit = _annual_map(nf, "operating_income")
        series = [(fy, ebit[fy] / rev[fy]) for fy in sorted(rev) if fy in ebit and rev[fy]]
        return _trend_from(series[-years:], "EBIT Margin")
    if kind == "fcf":
        cfo = _annual_map(nf, "cfo")
        capex = _annual_map(nf, "capex")
        series = []
        for fy in sorted(rev):
            if fy in cfo and fy in capex and rev[fy]:
                series.append((fy, (cfo[fy] - capex[fy]) / rev[fy]))
        return _trend_from(series[-years:], "FCF Margin")
    return _trend_from([], kind)


def dilution(nf: NormalizedFacts, *, years: int = 10) -> Trend:
    """Track diluted shares outstanding over time - rising shares = dilution."""
    shares = _annual_map(nf, "shares_diluted")
    series = [(fy, shares[fy]) for fy in sorted(shares)]
    return _trend_from(series[-years:], "Diluted Shares")


def fcf_trend(nf: NormalizedFacts, *, years: int = 10) -> Trend:
    cfo = _annual_map(nf, "cfo")
    capex = _annual_map(nf, "capex")
    series = [(fy, cfo[fy] - capex[fy]) for fy in sorted(cfo) if fy in capex]
    return _trend_from(series[-years:], "Free Cash Flow")


def owner_earnings(nf: NormalizedFacts, *, years: int = 10) -> Trend:
    """Buffett-style owner earnings: CFO - maintenance capex.
    Proxy maintenance capex as min(capex, D&A)."""
    cfo = _annual_map(nf, "cfo")
    capex = _annual_map(nf, "capex")
    da = _annual_map(nf, "da")
    series: list[tuple[int, float]] = []
    for fy in sorted(cfo):
        if fy not in capex:
            continue
        maint = min(capex[fy], da.get(fy, capex[fy]))
        series.append((fy, cfo[fy] - maint))
    return _trend_from(series[-years:], "Owner Earnings")


def reinvestment_rate(nf: NormalizedFacts, *, years: int = 10) -> Trend:
    """Reinvestment = (Capex - D&A + Change in Working Capital) / NOPAT.
    Simplified to capex / operating cash flow for robustness."""
    cfo = _annual_map(nf, "cfo")
    capex = _annual_map(nf, "capex")
    series: list[tuple[int, float]] = []
    for fy in sorted(cfo):
        if fy in capex and cfo[fy]:
            series.append((fy, capex[fy] / cfo[fy]))
    return _trend_from(series[-years:], "Reinvestment Rate")


# ---------------------------------------------------------------------------
# Heuristic scores
# ---------------------------------------------------------------------------


def _clip(x: float, lo: float = 0, hi: float = 100) -> float:
    return max(lo, min(hi, x))


def moat_score(nf: NormalizedFacts) -> dict[str, Any]:
    """Composite heuristic that leans on things competitive moats show up as:
    durable high gross/EBIT margins, durable high ROIC, pricing power
    (revenue growth without margin compression), and low reinvestment needs.
    Output is 0-100 with sub-components."""
    gm = margin_trend(nf, "gross")
    ebitm = margin_trend(nf, "ebit")
    roic = roic_trend(nf)

    # Durability: high average + low stdev
    def durability(t: Trend, strong_threshold: float) -> float:
        if t.mean is None:
            return 0
        level = _clip((t.mean / strong_threshold) * 60, 0, 60)
        stab = 0
        if t.stdev is not None and t.mean:
            # Lower coefficient of variation = more stable.
            cv = abs(t.stdev / t.mean) if t.mean != 0 else 1
            stab = _clip(40 * (1 - min(cv, 1)), 0, 40)
        return level + stab

    gross_durability = durability(gm, strong_threshold=0.5)
    ebit_durability = durability(ebitm, strong_threshold=0.2)
    roic_durability = durability(roic, strong_threshold=0.15)

    score = (gross_durability + ebit_durability + roic_durability) / 3

    return {
        "score": round(score, 1),
        "grade": _score_to_grade(score),
        "components": {
            "gross_margin_durability": round(gross_durability, 1),
            "ebit_margin_durability": round(ebit_durability, 1),
            "roic_durability": round(roic_durability, 1),
        },
        "notes": [
            "High and stable gross margins often indicate pricing power.",
            "Stable ROIC above ~15% over a cycle is a hallmark of durable moats.",
            "This score is a heuristic, not a recommendation.",
        ],
    }


def capital_allocation_grade(nf: NormalizedFacts) -> dict[str, Any]:
    """Grade based on: buybacks sized to FCF, no excessive dilution, steady
    dividends (optional), sensible debt use."""
    cfo = _annual_map(nf, "cfo")
    capex = _annual_map(nf, "capex")
    buybacks = _annual_map(nf, "buybacks")
    dividends = _annual_map(nf, "dividends_paid")
    shares = _annual_map(nf, "shares_diluted")

    fcf = {fy: cfo[fy] - capex[fy] for fy in cfo if fy in capex}
    fcf_total = sum(v for v in fcf.values() if v > 0) or 1
    returned = sum(buybacks.get(fy, 0) + dividends.get(fy, 0) for fy in fcf)
    payout_of_fcf = returned / fcf_total

    # Dilution trend
    dilution_pct = None
    sh_items = sorted(shares.items())
    if len(sh_items) >= 2:
        first = sh_items[0][1]
        last = sh_items[-1][1]
        years = sh_items[-1][0] - sh_items[0][0]
        if first and years and first > 0 and last > 0:
            dilution_pct = ((last / first) ** (1 / years) - 1)

    score = 50
    notes: list[str] = []

    if 0.4 <= payout_of_fcf <= 1.1:
        score += 20
        notes.append("Returns ~all FCF to shareholders via buybacks + dividends.")
    elif payout_of_fcf > 1.3:
        score -= 15
        notes.append("Returning more than FCF (using debt or cash pile).")
    elif payout_of_fcf < 0.1:
        score -= 5
        notes.append("Retaining nearly all FCF - depends on reinvestment quality.")

    if dilution_pct is not None:
        if dilution_pct < -0.01:
            score += 20
            notes.append(f"Net buyback of {dilution_pct * 100:.1f}%/yr over reported period.")
        elif dilution_pct > 0.02:
            score -= 20
            notes.append(f"Dilution of {dilution_pct * 100:.1f}%/yr - owners getting smaller slice.")

    score = _clip(score)
    return {
        "score": round(score, 1),
        "grade": _score_to_grade(score),
        "notes": notes or ["Insufficient data to grade capital allocation."],
        "dilution_annualized": dilution_pct,
        "payout_of_fcf": payout_of_fcf,
    }


def resilience_score(nf: NormalizedFacts) -> dict[str, Any]:
    """Down-year count for FCF & EPS, max drawdown from peak."""
    eps = _annual_map(nf, "eps_diluted")
    cfo = _annual_map(nf, "cfo")
    capex = _annual_map(nf, "capex")
    fcf = {fy: cfo[fy] - capex[fy] for fy in cfo if fy in capex}

    def down_years(series: dict[int, float]) -> int:
        years = sorted(series)
        count = 0
        for i in range(1, len(years)):
            if series[years[i]] < series[years[i - 1]]:
                count += 1
        return count

    def max_dd(series: dict[int, float]) -> float | None:
        values = [series[y] for y in sorted(series)]
        if not values:
            return None
        peak = values[0]
        worst = 0
        for v in values:
            if v > peak:
                peak = v
            if peak:
                dd = (v - peak) / abs(peak)
                if dd < worst:
                    worst = dd
        return worst

    eps_dd = max_dd(eps)
    fcf_dd = max_dd(fcf)
    eps_down = down_years(eps)
    fcf_down = down_years(fcf)

    score = 50
    if eps_dd is not None:
        score += _clip(40 * (1 + eps_dd))  # eps_dd is negative; less negative = better
        score -= 20  # rebalance
    if fcf_down is not None:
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


def _score_to_grade(score: float) -> str:
    if score >= 85:
        return "A+"
    if score >= 75:
        return "A"
    if score >= 65:
        return "B+"
    if score >= 55:
        return "B"
    if score >= 45:
        return "C"
    if score >= 35:
        return "D"
    return "F"


def quality_view(
    nf: NormalizedFacts,
    *,
    years: int = 10,
    fy_end_adj_close: dict[str, float] | None = None,
) -> dict[str, Any]:
    from ..metrics.ratios import _collect_annual
    from .quality_history import quality_from_annual_rows, valuation_trends_from_annual_rows

    annual = _collect_annual(nf)
    hist = quality_from_annual_rows(annual, years=years)
    hist.pop("capital_allocation", None)
    hist.pop("resilience", None)
    val = valuation_trends_from_annual_rows(annual, fy_end_adj_close, years=years)
    return {
        **hist,
        **val,
        "history_years": years,
    }
