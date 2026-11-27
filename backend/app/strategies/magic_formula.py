"""Joel Greenblatt — Magic Formula.

Rank universe by (1) earnings yield and (2) return on capital, sum the two
ranks, pick the lowest combined rank. We use EBIT/EV (inverse of EV/EBIT)
and approximate ROC as ROIC. Greenblatt's original filter
excludes financials and utilities - we don't enforce that here.
"""
from __future__ import annotations

from .base import Filter, Strategy, register


class MagicFormulaStrategy(Strategy):
    def filter_and_rank(
        self,
        rows: list[dict],
        *,
        overrides: dict[str, float] | None = None,
    ) -> list[dict]:
        filtered = super().filter_and_rank(rows, overrides=overrides)
        ranked_inputs = [
            row for row in filtered
            if row.get("ev_ebit") and row["ev_ebit"] > 0 and row.get("roic") is not None
        ]
        earnings_rank = {
            row["ticker"]: idx
            for idx, row in enumerate(
                sorted(ranked_inputs, key=lambda r: 1 / r["ev_ebit"], reverse=True),
                start=1,
            )
        }
        roic_rank = {
            row["ticker"]: idx
            for idx, row in enumerate(
                sorted(ranked_inputs, key=lambda r: r["roic"], reverse=True),
                start=1,
            )
        }
        out: list[dict] = []
        for row in ranked_inputs:
            r = dict(row)
            combined = earnings_rank[row["ticker"]] + roic_rank[row["ticker"]]
            r["earnings_yield_ebit_ev"] = 1 / row["ev_ebit"]
            r["strategy_score"] = -combined
            r["magic_formula_rank"] = combined
            out.append(r)
        out.sort(key=lambda r: r["magic_formula_rank"])
        return out


STRATEGY = register(
    MagicFormulaStrategy(
        slug="magic_formula",
        name="Greenblatt — Magic Formula",
        lineage="Joel Greenblatt / Gotham Capital",
        description=(
            "Rank companies by earnings yield (EBIT/EV) and return on invested capital, "
            "then buy those with the best combined rank. Systematic, mechanical."
        ),
        filters=[
            Filter("roic", ">=", 0.10, "ROIC >= 10%", "Basic capital-return threshold"),
            Filter("market_cap", ">=", 5e8, "Market cap >= $500M", "Skip micro-caps"),
            Filter("ev_ebit", "<=", 15, "EV/EBIT <= 15x", "Reasonably priced on EBIT"),
        ],
        scorer=None,
        notes=[
            "Greenblatt excluded financials and utilities - apply judgment manually.",
            "Ranks by EBIT/EV and ROIC, then sorts by the best combined rank.",
        ],
    )
)
