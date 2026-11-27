"""Pluggable investor-strategy screeners.

Each strategy is a self-contained module exposing a `STRATEGY` object that
derives from :class:`Strategy`.  New strategies are auto-discovered by
importing this package - no central registry edits needed beyond an import
line below.

A strategy declares:
  * slug / name / lineage / description / notes
  * default filter thresholds (applied unless overridden by the request)
  * an optional `score(row)` callable used to rank qualifying rows

The screener endpoint calls `filter_and_rank` on the resolved strategy.
"""
from __future__ import annotations

from .base import Strategy, STRATEGIES, register
from . import net_net  # noqa: F401
from . import quality_compounder  # noqa: F401
from . import quality_below_200dma  # noqa: F401
from . import fcf_divergence  # noqa: F401
from . import magic_formula  # noqa: F401
from . import li_lu_compounder  # noqa: F401
from . import buffett_moat  # noqa: F401
from . import charlie_quality  # noqa: F401
from . import lynch_gamp  # noqa: F401
from . import deep_value  # noqa: F401
from . import dividend_growth  # noqa: F401
from . import buffett_7x_ebit  # noqa: F401
from . import week_52_lows  # noqa: F401
from . import lynch_peg  # noqa: F401
from . import spinoffs  # noqa: F401
from . import hedge_fund_ideas_q4_2025  # noqa: F401
from . import templeton  # noqa: F401


def get(slug: str) -> Strategy | None:
    return STRATEGIES.get(slug)


def all_strategies() -> list[Strategy]:
    return list(STRATEGIES.values())


__all__ = ["Strategy", "STRATEGIES", "register", "get", "all_strategies"]
