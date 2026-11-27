"""Ben Graham / early Buffett net-net screen."""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    ncav_to_cap = row.get("ncav_to_market_cap") or 0
    fcf_yield = row.get("fcf_yield") or 0
    net_cash = row.get("net_cash") or 0
    return (ncav_to_cap * 100) + (fcf_yield * 25) + (net_cash / 1_000_000_000)


STRATEGY = register(
    Strategy(
        slug="net_net",
        name="Net-Net Ben Graham",
        lineage="Benjamin Graham / early Buffett",
        description=(
            "Classic asset-value bargain screen: current assets minus total liabilities "
            "must exceed the entire market capitalization."
        ),
        filters=[
            Filter("ncav_to_market_cap", ">=", 1.0, "NCAV / Market Cap >= 1.0", "Current assets minus total liabilities covers the market cap"),
            Filter("market_cap", ">=", 5e7, "Market cap >= $50M", "Avoid the tiniest shells by default"),
        ],
        scorer=_score,
        notes=[
            "Net-nets are statistically cheap, not necessarily good businesses.",
            "NCAV is current assets minus total liabilities.",
            "Offshore Yahoo rows need a wide regional ticker list — classic net-nets are uncommon on large caps.",
        ],
    )
)
