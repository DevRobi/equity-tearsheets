"""Peter Lynch — PEG below 1.

PEG = P/E divided by EPS growth (here: trailing P/E over 3-year EPS CAGR from SEC
annuals). Lynch’s rule of thumb: fair value ≈ PEG of 1; below 1 suggests the
market is paying less than one times the growth rate for each dollar of
earnings — i.e. growth may be underpriced. Uses the same PEG as the equity sheet
(updated with each screener run / cache TTL).
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    peg = row.get("peg")
    if peg is None or peg <= 0:
        return float("-inf")
    return -float(peg)


STRATEGY = register(
    Strategy(
        slug="lynch_peg",
        name="Lynch — PEG < 1",
        lineage="Peter Lynch / One Up on Wall Street",
        description=(
            "Companies whose PEG ratio is strictly below 1: P/E divided by EPS "
            "growth (3y CAGR). Near fair value when PEG ≈ 1; below 1 suggests "
            "growth may be underpriced vs. the multiple."
        ),
        filters=[
            Filter(
                "peg",
                "<",
                1.0,
                "PEG < 1",
                "P/E below the earnings growth rate on a Lynch-style PEG.",
            ),
        ],
        scorer=_score,
        notes=[
            "PEG uses TTM P/E and 3-year EPS CAGR from SEC annual history (see equity sheet).",
            "Stocks without four annual EPS points or non-positive growth have no PEG and drop out.",
            "Tighten or loosen with “Max PEG” (e.g. 0.7 for only deep discounts).",
        ],
    )
)
