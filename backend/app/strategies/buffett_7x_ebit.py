"""Warren Buffett — “7× EBIT” purchase yardstick (EV/EBIT cap).

Often summarized as paying no more than on the order of 7× pretax earnings for
a business. Public-market analog: enterprise value versus trailing twelve
month operating income (EBIT). Excludes operating losses and ranks survivors by
lowest multiple (cheapest) first.
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    """Lower EV/EBIT is cheaper for a given operating yield."""
    ev_e = row.get("ev_ebit")
    if ev_e is None or ev_e <= 0:
        return float("-inf")
    return -float(ev_e)


STRATEGY = register(
    Strategy(
        slug="buffett_7x_ebit",
        name="Buffett — 7× EBIT Yardstick",
        lineage="Warren Buffett / reported acquisition discipline",
        description=(
            "Finds stocks whose enterprise value is at most ~7× trailing "
            "EBIT (TTM operating income from SEC facts vs. EV from market data). "
            "Screens out operating losses via a non-negative EBIT margin."
        ),
        filters=[
            Filter(
                "ebit_margin",
                ">=",
                0.0,
                "EBIT margin ≥ 0",
                "TTM operating income not negative versus revenue; skips loss-making ops.",
            ),
            Filter(
                "ev_ebit",
                "<=",
                7.0,
                "EV/EBIT ≤ 7×",
                "Enterprise value relative to trailing operating earnings.",
            ),
        ],
        scorer=_score,
        notes=[
            "EV/EBIT uses your computed enterprise value and SEC-derived TTM EBIT.",
            "Financials and other sectors where EBIT is not an apples-to-apples field need manual review.",
        ],
    )
)
