"""Pabrai-style FCF / price divergence.

Hunts for companies whose owner-earnings have increased year over year while
the stock price declined. The bet is that cash-flow progress eventually
drags market value along with it; the risk is that the market sees something
the screener does not.

Filters:
  * FCF increased in each of the last four YoY intervals
  * 5-year FCF CAGR >= 0%  (business is not shrinking cash over the window)
  * 5-year share-price return <= 0  (raw closing price did not advance)
  * FCF / net income >= 0.5  (earnings actually convert to cash; not a paper story)
  * Positive FCF yield  (trading at a real owner-earnings yield today)

Ranking rewards the biggest "gap" between cash-flow growth and price
action, with a soft boost for high FCF yield and a moat tailwind.
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    fcf_g = row.get("fcf_5y") or 0
    price_ret = row.get("price_return_5y")
    fcf_yld = row.get("fcf_yield") or 0
    moat = row.get("moat_score") or 0
    streak = row.get("fcf_positive_yoy_years") or 0
    gap = (fcf_g - price_ret) if price_ret is not None else fcf_g
    return (gap * 100) + (streak * 10) + (fcf_yld * 50) + (moat * 0.25)


STRATEGY = register(
    Strategy(
        slug="pabrai_fcf_price",
        name="Pabrai - Falling Price, Rising FCF",
        lineage="Mohnish Pabrai / cloning + mispriced cash flow",
        description=(
            "Companies with free cash flow increasing year over year while the "
            "stock price has declined. Looks for cash-flow progress the market "
            "has stopped rewarding."
        ),
        filters=[
            Filter("fcf_positive_yoy_years", ">=", 4, "FCF YoY increases >= 4", "FCF rose in each of the last four annual intervals"),
            Filter("fcf_5y", ">=", 0.0, "FCF 5y CAGR >= 0%", "Five-year cash flow did not shrink overall"),
            Filter("price_return_5y", "<=", 0.0, "5y Price Return <= 0%", "Stock is flat or down"),
            Filter("fcf_to_ni", ">=", 0.50, "FCF / Net Income >= 50%", "Earnings convert to cash, not just accruals"),
            Filter("fcf_yield", ">=", 0.03, "FCF Yield >= 3%", "Still a real owner-earnings yield today"),
        ],
        scorer=_score,
        notes=[
            "Price returns use raw closes, because this screen specifically wants falling share prices.",
            "A wide gap is interesting, not automatically safe - check why the market disagrees.",
        ],
    )
)
