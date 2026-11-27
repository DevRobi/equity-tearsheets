"""Munger style: quality over everything.

Charlie famously said the #1 idea is: "A great business at a fair price is
superior to a fair business at a great price." This screen leans harder on
quality (ROIC durability, margins, moat) and is more permissive on price.
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    roic = row.get("roic") or 0
    moat = row.get("moat_score") or 0
    gm = row.get("gross_margin") or 0
    fm = row.get("fcf_margin") or 0
    return (roic * 150) + (moat * 1.0) + (gm * 20) + (fm * 40)


STRATEGY = register(
    Strategy(
        slug="charlie_quality",
        name="Munger — Quality First",
        lineage="Charlie Munger / Daily Journal",
        description=(
            "Prioritize business quality: ROIC, margins, and moat durability. "
            "Willing to pay up somewhat; avoids overpaying wildly."
        ),
        filters=[
            Filter("roic", ">=", 0.20, "ROIC ≥ 20%", "Truly excellent capital returns"),
            Filter("gross_margin", ">=", 0.40, "Gross Margin ≥ 40%", "Pricing power"),
            Filter("fcf_margin", ">=", 0.15, "FCF Margin ≥ 15%", "Cash generation"),
            Filter("moat_score", ">=", 65, "Moat score ≥ 65", "Durable competitive position"),
            Filter("p_fcf", "<=", 50, "P/FCF ≤ 50×", "Don't grossly overpay"),
        ],
        scorer=_score,
        notes=[
            "Quality compounds. Time is the friend of a wonderful business.",
        ],
    )
)
