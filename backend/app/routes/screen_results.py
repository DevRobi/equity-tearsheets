"""Read (and trigger) materialized screen results.

These are the pre-computed screen runs produced by the background job. The
Screens tab reads from here so results appear instantly without re-scanning.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException

from ..jobs.screen_jobs import run_and_store_screen
from ..repository import latest_screen_run, list_latest_screen_runs

router = APIRouter(prefix="/api/screen-results", tags=["screen-results"])


@router.get("")
async def list_results() -> dict[str, Any]:
    """Latest run per (strategy, market), without row payloads."""
    return {"runs": await list_latest_screen_runs()}


@router.get("/{strategy}/{market}")
async def get_result(strategy: str, market: str) -> dict[str, Any]:
    run = await latest_screen_run(
        strategy,
        market.lower(),
        include_rows=True,
        only_complete=False,
    )
    if run is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No stored results for {strategy}/{market}. "
                "Trigger a run or wait for the scheduled job."
            ),
        )
    return run


@router.post("/{strategy}/{market}/run")
async def trigger_run(
    strategy: str, market: str, background: BackgroundTasks
) -> dict[str, Any]:
    """Kick off a materialization run in the background and return immediately."""
    background.add_task(run_and_store_screen, strategy, market.lower())
    return {"status": "scheduled", "strategy": strategy, "market": market.lower()}
