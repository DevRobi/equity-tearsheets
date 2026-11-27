"""Simple DCF + reverse-DCF for a margin-of-safety check.

Keep assumptions transparent and conservative.  The UI should expose the
knobs (growth rate, terminal growth, discount rate) so a user can stress
test.  Output is an intrinsic-value-per-share estimate and an implied
growth rate the market currently prices in (reverse-DCF).
"""
from __future__ import annotations

from typing import Any


def _safe(n: float | None) -> bool:
    return n is not None and n == n  # handles NaN


def simple_dcf(
    *,
    fcf_ttm: float | None,
    shares_outstanding: float | None,
    net_cash: float | None,
    growth_1_5: float = 0.10,
    growth_6_10: float = 0.05,
    terminal_growth: float = 0.025,
    discount_rate: float = 0.10,
    years: int = 10,
) -> dict[str, Any] | None:
    """Two-stage DCF: years 1-5 grow at growth_1_5, years 6-10 at growth_6_10,
    terminal value via Gordon growth at terminal_growth, discounted at
    discount_rate. Adds net cash to equity value."""
    if not _safe(fcf_ttm) or not _safe(shares_outstanding) or fcf_ttm is None or shares_outstanding in (None, 0):
        return None
    if discount_rate <= terminal_growth:
        return None

    flows: list[float] = []
    pv_sum = 0.0
    fcf = fcf_ttm
    for y in range(1, years + 1):
        g = growth_1_5 if y <= 5 else growth_6_10
        fcf = fcf * (1 + g)
        pv = fcf / (1 + discount_rate) ** y
        flows.append({"year": y, "fcf": fcf, "pv": pv, "growth": g})  # type: ignore[arg-type]
        pv_sum += pv

    terminal = flows[-1]["fcf"] * (1 + terminal_growth) / (discount_rate - terminal_growth)
    terminal_pv = terminal / (1 + discount_rate) ** years

    equity_value = pv_sum + terminal_pv + (net_cash or 0.0)
    per_share = equity_value / shares_outstanding

    return {
        "inputs": {
            "fcf_ttm": fcf_ttm,
            "shares_outstanding": shares_outstanding,
            "net_cash": net_cash,
            "growth_1_5": growth_1_5,
            "growth_6_10": growth_6_10,
            "terminal_growth": terminal_growth,
            "discount_rate": discount_rate,
            "years": years,
        },
        "flows": flows,
        "terminal_value": terminal,
        "terminal_pv": terminal_pv,
        "enterprise_pv": pv_sum + terminal_pv,
        "equity_value": equity_value,
        "intrinsic_per_share": per_share,
    }


def reverse_dcf(
    *,
    price: float | None,
    fcf_ttm: float | None,
    shares_outstanding: float | None,
    net_cash: float | None,
    terminal_growth: float = 0.025,
    discount_rate: float = 0.10,
    years: int = 10,
) -> dict[str, Any] | None:
    """Solve for the constant 10y growth rate that justifies today's price.
    Uses bisection. Returns that implied growth."""
    if not all(_safe(v) for v in (price, fcf_ttm, shares_outstanding)):
        return None
    if fcf_ttm is None or fcf_ttm <= 0 or shares_outstanding in (None, 0) or price in (None, 0):
        return None
    if discount_rate <= terminal_growth:
        return None

    target_equity = price * shares_outstanding

    def equity_value(g: float) -> float:
        pv = 0.0
        fcf = fcf_ttm
        for y in range(1, years + 1):
            fcf = fcf * (1 + g)
            pv += fcf / (1 + discount_rate) ** y
        terminal = fcf * (1 + terminal_growth) / (discount_rate - terminal_growth)
        pv += terminal / (1 + discount_rate) ** years
        return pv + (net_cash or 0.0)

    lo, hi = -0.20, 0.60
    # If the price isn't even reachable at hi, return None
    if equity_value(hi) < target_equity:
        return {"implied_growth": None, "note": "Market price implies growth above 60%/yr - unusual."}
    if equity_value(lo) > target_equity:
        return {"implied_growth": None, "note": "Market price implies decline worse than -20%/yr."}

    for _ in range(60):
        mid = (lo + hi) / 2
        v = equity_value(mid)
        if v > target_equity:
            hi = mid
        else:
            lo = mid
    implied = (lo + hi) / 2
    return {
        "implied_growth": implied,
        "inputs": {
            "price": price,
            "fcf_ttm": fcf_ttm,
            "shares_outstanding": shares_outstanding,
            "net_cash": net_cash,
            "terminal_growth": terminal_growth,
            "discount_rate": discount_rate,
            "years": years,
        },
    }
