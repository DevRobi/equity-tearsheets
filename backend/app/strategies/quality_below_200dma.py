"""Quality compounders trading below the 200-day moving average (split-adjusted close)."""
from __future__ import annotations

from .base import Filter, Strategy, register
from .quality_compounder import STRATEGY as QC


def _score(row: dict) -> float:
    from . import quality_compounder as qc

    base = qc._score(row)
    r = row.get("price_to_sma200")
    if r is None or r >= 1.0:
        return base
    return base + (1.0 - r) * 35.0


STRATEGY = register(
    Strategy(
        slug="quality_below_200dma",
        name="Quality below 200 DMA",
        lineage="Quality + technical pullback",
        description=(
            "Same discipline as the Late Buffett / Munger / Li Lu quality compounder screen, "
            "but only names whose last adjusted close sits under its 200-day simple moving average."
        ),
        filters=[
            *QC.filters,
            Filter(
                "price_to_sma200",
                "<",
                1.0,
                "Price below 200 DMA",
                "Adjusted close under the 200-day SMA (Yahoo history).",
            ),
        ],
        scorer=_score,
        notes=[
            "200 DMA uses Yahoo split/dividend-adjusted daily closes; fundamentals stay filing-based for SEC names.",
            "International rows use Yahoo-only fundamentals plus a TTM-based moat-style heuristic score.",
        ],
    )
)
