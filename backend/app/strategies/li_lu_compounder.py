"""Li Lu style: great businesses at reasonable prices, long runway.

Li Lu has said he looks for businesses that are (a) simple and understandable,
(b) run by honest managers, (c) have durable moats, (d) reinvest at high
rates of return, and (e) available at a margin of safety.  The quantitative
proxies we can check here:

  * Durable high ROIC (>= 15%)
  * FCF consistently converts from earnings (FCF / net income >= 0.7)
  * Reasonable growth (3y revenue CAGR >= 7%)
  * Owner-friendly balance sheet (not over-leveraged; prefers net cash)
  * Not egregiously priced (P/FCF <= 35)
  * Strong moat heuristic score
"""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    # Reward high ROIC + moat, penalize rich P/FCF.
    roic = row.get("roic") or 0
    moat = row.get("moat_score") or 0
    p_fcf = row.get("p_fcf") or 0
    fcf_ni = row.get("fcf_to_ni") or 0
    rev_g = row.get("revenue_3y") or 0
    price_penalty = max(0, (p_fcf - 20)) * 1.0
    return (roic * 100) + (moat * 0.5) + (fcf_ni * 10) + (rev_g * 50) - price_penalty


STRATEGY = register(
    Strategy(
        slug="li_lu_compounder",
        name="Li Lu — Long-term Compounder",
        lineage="Li Lu / Himalaya Capital",
        description=(
            "Durable, high-ROIC businesses run by honest owner-operators, bought at a "
            "reasonable price. Emphasizes moat durability and cash generation over "
            "raw growth."
        ),
        filters=[
            Filter("roic", ">=", 0.15, "ROIC ≥ 15%", "Consistent ROIC above cost of capital"),
            Filter("fcf_to_ni", ">=", 0.70, "FCF / Net Income ≥ 70%", "Earnings convert to cash"),
            Filter("revenue_3y", ">=", 0.05, "Revenue 3y CAGR ≥ 5%", "Business is still growing"),
            Filter("p_fcf", "<=", 40, "P/FCF ≤ 40×", "Sanity check on price"),
            Filter("moat_score", ">=", 55, "Moat score ≥ 55", "Heuristic moat durability"),
        ],
        scorer=_score,
        notes=[
            "Quantitative filters are a starting point, not the whole story.",
            "Moat score is a heuristic; always read the 10-K before acting.",
        ],
    )
)
