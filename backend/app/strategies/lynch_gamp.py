"""Peter Lynch — Growth At a Reasonable Price (GARP).

Lynch popularized PEG as a sanity check: a company with P/E equal to its
growth rate is "fairly" priced; below 1 is cheap-for-the-growth.
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    pe = row.get("pe_ttm") or 0
    g = row.get("eps_3y") or 0
    if pe <= 0 or g <= 0:
        return 0
    peg = pe / (g * 100)
    return -peg  # lower PEG => higher score


STRATEGY = register(
    Strategy(
        slug="lynch_gamp",
        name="Lynch — Growth At a Reasonable Price",
        lineage="Peter Lynch / Fidelity Magellan",
        description=(
            "Growing businesses where the P/E is at or below the growth rate. "
            "Balances growth with valuation discipline."
        ),
        filters=[
            Filter("eps_3y", ">=", 0.12, "EPS 3y CAGR ≥ 12%", "Meaningful growth"),
            Filter("revenue_3y", ">=", 0.08, "Revenue 3y CAGR ≥ 8%", "Top-line growth confirming"),
            Filter("pe_ttm", "<=", 30, "P/E ≤ 30×", "Not frothy"),
            Filter("fcf_to_ni", ">=", 0.50, "FCF / Net Income ≥ 50%", "Growth backed by cash"),
        ],
        scorer=_score,
        notes=[
            "Peter Lynch's PEG rule of thumb: below 1 is attractive, above 2 is rich.",
        ],
    )
)
