"""Dividend Growth / Chowder.

Companies with consistent dividend growth, strong cash coverage, and a
non-trivial starting yield.  Chowder Number = dividend yield + 5y dividend
CAGR (loose rule of thumb).
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    y = row.get("fcf_yield") or 0
    div_g = row.get("eps_3y") or 0  # proxy - we don't fan out dps growth into the row yet
    return (y * 100) + (div_g * 50)


STRATEGY = register(
    Strategy(
        slug="dividend_growth",
        name="Dividend Growth — Compounders that Pay",
        lineage="Jeremy Siegel / Chowder Rule",
        description=(
            "Reliable compounders with growing dividends, well-covered by cash flow. "
            "Good proxy for durable, mature business quality."
        ),
        filters=[
            Filter("fcf_to_ni", ">=", 0.70, "FCF / Net Income ≥ 70%", "Dividend safety"),
            Filter("roic", ">=", 0.12, "ROIC ≥ 12%", "Capital discipline"),
            Filter("p_fcf", "<=", 30, "P/FCF ≤ 30×", "Not overpaying for yield"),
        ],
        scorer=_score,
        notes=[
            "This screen uses FCF / net income as a dividend-safety proxy. Verify payout ratio in the equity sheet.",
        ],
    )
)
