"""Strategy base class + registry.

A `Filter` is a declarative spec telling the screener how to compare a row's
metric to a threshold.  A `Strategy` is a bundle of filters + an optional
scoring function that orders qualifying rows.

The design goal is that adding a new strategy is a ~30-line file: declare the
filters, optionally define `score`, and register it.  No changes needed to
the router or other strategies.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal

Comparator = Literal[">=", "<=", "==", ">", "<"]
FilterCombine = Literal["all", "any"]


@dataclass(slots=True)
class Filter:
    field: str               # row key, e.g. "roic", "p_fcf"
    cmp: Comparator
    threshold: float
    label: str               # human-readable label for UI
    description: str = ""

    def passes(self, value: float | None) -> bool:
        if value is None:
            return False
        if self.cmp == ">=":
            return value >= self.threshold
        if self.cmp == "<=":
            return value <= self.threshold
        if self.cmp == ">":
            return value > self.threshold
        if self.cmp == "<":
            return value < self.threshold
        if self.cmp == "==":
            return value == self.threshold
        return False

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "cmp": self.cmp,
            "threshold": self.threshold,
            "label": self.label,
            "description": self.description,
        }


Scorer = Callable[[dict[str, Any]], float]


@dataclass(slots=True)
class Strategy:
    slug: str
    name: str
    lineage: str
    description: str
    filters: list[Filter] = field(default_factory=list)
    scorer: Scorer | None = None
    notes: list[str] = field(default_factory=list)
    # "all" = AND every filter; "any" = OR (match at least one)
    filter_combine: FilterCombine = "all"

    def effective_filters(self, overrides: dict[str, float] | None = None) -> list[Filter]:
        effective: list[Filter] = []
        for f in self.filters:
            thr = f.threshold
            override_key = f"{f.field}:{f.cmp}"
            if overrides and override_key in overrides and overrides[override_key] is not None:
                thr = overrides[override_key]
            elif overrides and f.field in overrides and overrides[f.field] is not None:
                thr = overrides[f.field]
            effective.append(Filter(f.field, f.cmp, thr, f.label, f.description))
        return effective

    def passes_filters(self, row: dict[str, Any], overrides: dict[str, float] | None = None) -> bool:
        effective = self.effective_filters(overrides)
        if self.filter_combine == "any":
            return any(filt.passes(row.get(filt.field)) for filt in effective)
        return all(filt.passes(row.get(filt.field)) for filt in effective)

    def annotate_for_rank(self, row: dict[str, Any]) -> dict[str, Any]:
        r = dict(row)
        if self.scorer is not None:
            try:
                r["strategy_score"] = self.scorer(row)
            except Exception:
                r["strategy_score"] = None
        return r

    def filter_and_rank(
        self,
        rows: list[dict[str, Any]],
        *,
        overrides: dict[str, float] | None = None,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for row in rows:
            if not self.passes_filters(row, overrides):
                continue
            out.append(self.annotate_for_rank(row))
        if self.scorer is not None:
            out.sort(key=lambda r: (r.get("strategy_score") or float("-inf")), reverse=True)
        else:
            out.sort(key=lambda r: (r.get("moat_score") or 0), reverse=True)
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "slug": self.slug,
            "name": self.name,
            "lineage": self.lineage,
            "description": self.description,
            "filters": [f.to_dict() for f in self.filters],
            "notes": self.notes,
            "has_scorer": self.scorer is not None,
            "filter_combine": self.filter_combine,
        }


STRATEGIES: dict[str, Strategy] = {}


def register(strategy: Strategy) -> Strategy:
    STRATEGIES[strategy.slug] = strategy
    return strategy
