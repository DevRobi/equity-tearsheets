"""Sir John Templeton–style deep global value headline screen."""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    """Prefer cheaper headline multiples among qualifiers (higher = better)."""
    pe = row.get("pe_ttm")
    pb = row.get("p_book")
    ey = (1.0 / pe) if pe and pe > 0 else 0.0
    inv_b = (1.0 / pb) if pb and pb > 0 else 0.0
    return ey * 200.0 + inv_b * 100.0


STRATEGY = register(
    Strategy(
        slug="templeton",
        name="Templeton value",
        lineage="Sir John Templeton",
        description=(
            "Headline contrarian value: trailing P/E at or below 15× **or** "
            "price-to-book strictly below 1× (trading below stated book value), "
            "as a first pass for neglected/multiple-driven bargains."
        ),
        filters=[
            Filter("pe_ttm", "<=", 15.0, "P/E ≤ 15×", "Below 15× trailing earnings multiple"),
            Filter("p_book", "<", 1.0, "P/B < 1×", "Market cap below book equity"),
        ],
        scorer=_score,
        filter_combine="any",
        notes=[
            "OR logic: a name qualifies if either multiple condition is met.",
            "P/B uses equity from the latest filing; banks and financials often truncate on raw book.",
            "Templeton also stressed diversification across geographies—this screen is fundamentals only.",
        ],
    )
)
