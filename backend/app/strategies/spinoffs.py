"""Curated spinoff watchlist.

Spinoffs are a persistent structural inefficiency: indexers and parents’ holders
often sell the stub for size, sector, or mandate reasons; sell-side coverage is
thin early on. This screen does not detect spins automatically — it restricts
the universe to tickers listed in `backend/data/spinoffs.txt` so you can
maintain a hand-curated set and layer fundamentals from the same row data as
other strategies.
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    """Favor smaller market caps within the list (heuristic: more “neglected”)."""
    m = row.get("market_cap")
    if m is None or m <= 0:
        return float("-inf")
    return -float(m)


STRATEGY = register(
    Strategy(
        slug="spinoffs",
        name="Spinoffs (Curated)",
        lineage="Joel Greenblatt / academic spinoff premium",
        description=(
            "Only securities in your curated spinoff list (`data/spinoffs.txt`). "
            "Pairs the documented spinoff effect with live SEC-based fundamentals — "
            "no automated spin detection; you control the universe."
        ),
        filters=[
            Filter(
                "spinoff_curated",
                "==",
                1.0,
                "On curated spinoff list",
                "Ticker appears in backend/data/spinoffs.txt.",
            ),
        ],
        scorer=_score,
        notes=[
            "Add or remove tickers in backend/data/spinoffs.txt (one per line; # comments ok).",
            "Restart the API after editing the file so the process reloads the list.",
            "Ranked with smaller market cap first — a simple illiquidity / neglect proxy.",
        ],
    )
)
