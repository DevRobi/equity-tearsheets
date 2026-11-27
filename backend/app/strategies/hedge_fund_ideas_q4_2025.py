"""Hedge Fund Ideas — curated Q4 2025 US picks.

Filters to a hand-maintained list (letters, conferences, public filings you
track). Not an automated 13F scrape — you own the symbol set in
`backend/data/hedge_fund_ideas_q4_2025.txt`.
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    m = row.get("market_cap")
    if m is None or m <= 0:
        return float("-inf")
    return -float(m)


STRATEGY = register(
    Strategy(
        slug="hedge_fund_ideas_q4_2025",
        name="Hedge Fund Ideas — Q4 2025",
        lineage="Curated idea log / letters & conferences",
        description=(
            "Top US stock picks from your curated list for Q4 2025 — sourced from "
            "manager letters, conference presentations, and filings you choose. "
            "Pairs the watchlist with live SEC fundamentals from the same screener engine."
        ),
        filters=[
            Filter(
                "hf_ideas_q4_2025",
                "==",
                1.0,
                "On HF ideas (Q4 2025) list",
                "Ticker appears in data/hedge_fund_ideas_q4_2025.txt.",
            ),
        ],
        scorer=_score,
        notes=[
            "Edit backend/data/hedge_fund_ideas_q4_2025.txt (one ticker per line).",
            "Restart the API after changes so the process reloads the file.",
            "Placeholder names ship in-repo; replace with picks from your own research.",
        ],
    )
)
