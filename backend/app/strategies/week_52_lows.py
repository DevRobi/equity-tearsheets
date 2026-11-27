"""Stocks trading near their 52-week low price.

Uses last price versus the trailing 52-week low from the same price source as
the equity sheet. `pct_above_52w_low` is (price − low) / low — e.g. 0.05 means
the quote sits 5% above the annual low.
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    """Closest to the 52w low (smallest pct above) ranks highest."""
    p = row.get("pct_above_52w_low")
    if p is None:
        return float("-inf")
    return -float(p)


STRATEGY = register(
    Strategy(
        slug="week_52_lows",
        name="Near 52-Week Lows",
        lineage="Deep value / contrarian price",
        description=(
            "Surfaces stocks whose last price is within a small band above the "
            "52-week low — useful for pullback hunting, turnover lists, or "
            "pairing with fundamental filters."
        ),
        filters=[
            Filter(
                "pct_above_52w_low",
                "<=",
                0.10,
                "≤ 10% above 52w low",
                "Last price is at most ~10% above the trailing 52-week low.",
            ),
        ],
        scorer=_score,
        notes=[
            "52-week range comes from the same yfinance window as the equity sheet.",
            "Tighten or loosen with the max % above 52w low override (e.g. 0.05 for 5%).",
        ],
    )
)
