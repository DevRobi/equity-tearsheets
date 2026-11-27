"""Buffett style: wonderful companies at fair prices.

Checks Buffett is repeatedly documented emphasizing: high and durable return
on equity, consistent earnings, low debt, reasonable P/E.
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    roe = row.get("roe") or 0
    roic = row.get("roic") or 0
    pe = row.get("pe_ttm") or 0
    gm = row.get("gross_margin") or 0
    price_penalty = max(0, (pe - 20)) * 2.0
    return (roe * 50) + (roic * 50) + (gm * 20) - price_penalty


STRATEGY = register(
    Strategy(
        slug="buffett_moat",
        name="Buffett — Wonderful Company, Fair Price",
        lineage="Warren Buffett / Berkshire Hathaway",
        description=(
            "High and durable ROE, consistent earnings, conservative balance sheet, "
            "understandable business, purchased at a fair earnings multiple."
        ),
        filters=[
            Filter("roe", ">=", 0.15, "ROE ≥ 15%", "Consistent high return on equity"),
            Filter("roic", ">=", 0.12, "ROIC ≥ 12%", "Returns above cost of capital"),
            Filter("fcf_to_ni", ">=", 0.70, "FCF / Net Income ≥ 70%", "Earnings back up with cash"),
            Filter("pe_ttm", "<=", 25, "P/E ≤ 25×", "Reasonable valuation"),
            Filter("gross_margin", ">=", 0.30, "Gross Margin ≥ 30%", "Pricing power proxy"),
        ],
        scorer=_score,
        notes=[
            "Price you pay matters - even great businesses can be bad investments at 40× FCF.",
        ],
    )
)
