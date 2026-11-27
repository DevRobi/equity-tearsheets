"""Run Group screen materialization from the command line.

Usage (from backend/):
    python -m app.jobs.cli              # run the full Group screen list
    python -m app.jobs.cli net_net sec  # run one strategy + market only
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from ..db import init_db
from .screen_groups import GROUP_SCREEN_ID
from .screen_jobs import run_and_store_screen, run_screen_group


async def _main(argv: list[str] | None) -> None:
    parser = argparse.ArgumentParser(description="Materialize Group screen to the database.")
    parser.add_argument(
        "args",
        nargs="*",
        help="Optional: STRATEGY MARKET for a single run instead of the full group.",
    )
    ns = parser.parse_args(argv)

    await init_db()

    if ns.args:
        strategy = ns.args[0]
        market = ns.args[1] if len(ns.args) > 1 else "sec"
        results = [await run_and_store_screen(strategy, market)]
    else:
        results = await run_screen_group(GROUP_SCREEN_ID)

    for r in results:
        print(r)


if __name__ == "__main__":
    asyncio.run(_main(sys.argv[1:]))
