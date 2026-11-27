"""Late Buffett / Munger / Li Lu quality compounder screen."""
from __future__ import annotations

from .base import Filter, Strategy, register


def _score(row: dict) -> float:
    roic = row.get("roic") or 0
    roe = row.get("roe") or 0
    moat = row.get("moat_score") or 0
    fcf_margin = row.get("fcf_margin") or 0
    fcf_to_ni = row.get("fcf_to_ni") or 0
    revenue_growth = row.get("revenue_3y") or 0
    p_fcf = row.get("p_fcf") or 0
    price_penalty = max(0, p_fcf - 25) * 1.5
    return (
        (roic * 120)
        + (roe * 50)
        + (fcf_margin * 45)
        + (fcf_to_ni * 12)
        + (revenue_growth * 50)
        + (moat * 0.8)
        - price_penalty
    )


STRATEGY = register(
    Strategy(
        slug="quality_compounder",
        name="Late Buffett - Munger - Li Lu Quality Compounders",
        lineage="Late Buffett / Charlie Munger / Li Lu",
        description=(
            "Great businesses at fair prices: durable high-return companies with "
            "cash earnings, pricing power, a moat, and enough growth runway to compound."
        ),
        filters=[
            Filter("roic", ">=", 0.15, "ROIC >= 15%", "High returns on reinvested capital"),
            Filter("roe", ">=", 0.15, "ROE >= 15%", "Shareholder capital earns attractive returns"),
            Filter("fcf_margin", ">=", 0.10, "FCF Margin >= 10%", "Business converts sales into owner earnings"),
            Filter("fcf_to_ni", ">=", 0.70, "FCF / Net Income >= 70%", "Accounting earnings show up as cash"),
            Filter("revenue_3y", ">=", 0.04, "Revenue 3y CAGR >= 4%", "Still has a compounding runway"),
            Filter("moat_score", ">=", 60, "Moat score >= 60", "Durable competitive position"),
            Filter("p_fcf", "<=", 35, "P/FCF <= 35x", "Fair price discipline"),
            Filter("market_cap", ">=", 1e9, "Market cap >= $1B", "Default liquidity floor"),
        ],
        scorer=_score,
        notes=[
            "Blends late Buffett's wonderful-company discipline, Munger's quality bias, and Li Lu's moat-plus-runway lens.",
            "The screen is a starting point; management quality and durability still need reading.",
        ],
    )
)
