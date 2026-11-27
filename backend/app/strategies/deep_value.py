"""Graham / Schloss — Deep Value.

Statistically cheap names with a margin of safety in assets or cash flow.
Deliberately price-driven; quality is secondary.
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    # Reward high FCF yield and low P/FCF.
    fcf_yld = row.get("fcf_yield") or 0
    p_fcf = row.get("p_fcf")
    inv_pfcf = (1.0 / p_fcf) if p_fcf and p_fcf > 0 else 0
    return (fcf_yld * 100) + (inv_pfcf * 100)


STRATEGY = register(
    Strategy(
        slug="deep_value",
        name="Graham / Schloss — Deep Value",
        lineage="Benjamin Graham / Walter Schloss",
        description=(
            "Statistically cheap names on cash-flow or asset basis. Accept lower "
            "quality in exchange for a very wide margin of safety."
        ),
        filters=[
            Filter("p_fcf", "<=", 12, "P/FCF ≤ 12×", "Cheap on cash flow"),
            Filter("fcf_yield", ">=", 0.08, "FCF Yield ≥ 8%", "Owner earnings yield"),
            Filter("ev_ebitda", "<=", 8, "EV/EBITDA ≤ 8×", "Cheap on enterprise value"),
        ],
        scorer=_score,
        notes=[
            "Deep value often implies a real-world reason the stock is cheap. Diligence required.",
        ],
    )
)
