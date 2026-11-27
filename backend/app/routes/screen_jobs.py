"""Group screen: manual batch runs of strategy × market materializations."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from ..jobs.screen_groups import GROUP_SCREEN_ID, get_screen_job_group
from ..jobs.group_run_status import clear_status, finish_group_run, read_status, start_group_run
from ..jobs.screen_groups_store import add_pair, group_payload, remove_pair
from ..jobs.screen_jobs import create_group_screen_runs, run_screen_group

log = logging.getLogger("valueline.screen_jobs")

router = APIRouter(prefix="/api/screen-jobs", tags=["screen-jobs"])


def _run_screen_group_sync(
    group_id: str,
    precreated_run_ids: dict[tuple[str, str], int] | None = None,
) -> None:
    """Own event loop in a worker thread — keeps the API responsive for auth, etc."""
    asyncio.run(run_screen_group(group_id, precreated_run_ids=precreated_run_ids))


async def _run_group_in_worker(
    group_id: str,
    precreated_run_ids: dict[tuple[str, str], int] | None = None,
) -> None:
    try:
        await asyncio.to_thread(_run_screen_group_sync, group_id, precreated_run_ids)
    except Exception:
        log.exception("Group screen %s failed in worker", group_id)
        finish_group_run(failed=True)


class PairPayload(BaseModel):
    strategy: str
    market: str


def _groups_response() -> dict[str, Any]:
    group = group_payload()
    return {
        "group": group,
        "groups": [group],
        "active_group_id": GROUP_SCREEN_ID,
    }


@router.get("/groups")
async def list_groups() -> dict[str, Any]:
    return _groups_response()


@router.post("/groups/{group_id}/pairs")
async def append_pair(group_id: str, payload: PairPayload) -> dict[str, Any]:
    if group_id.strip().lower() not in (GROUP_SCREEN_ID, "core"):
        raise HTTPException(status_code=404, detail="Only Group screen is supported.")
    try:
        _group, added = add_pair(group_id, payload.strategy, payload.market)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "added": added, **_groups_response()}


@router.delete("/groups/{group_id}/pairs/{strategy}/{market}")
async def drop_pair(group_id: str, strategy: str, market: str) -> dict[str, Any]:
    if group_id.strip().lower() not in (GROUP_SCREEN_ID, "core"):
        raise HTTPException(status_code=404, detail="Only Group screen is supported.")
    try:
        remove_pair(group_id, strategy, market)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, **_groups_response()}


@router.get("/groups/{group_id}/run-status")
async def group_run_status(group_id: str) -> dict[str, Any]:
    if group_id.strip().lower() not in (GROUP_SCREEN_ID, "core"):
        raise HTTPException(status_code=404, detail="Only Group screen is supported.")
    status = read_status()
    if status is None:
        return {"status": "idle"}
    return status


@router.delete("/groups/{group_id}/run-status")
async def dismiss_group_run_status(group_id: str) -> dict[str, Any]:
    """Clear server-side run banner state after the user dismisses it."""
    if group_id.strip().lower() not in (GROUP_SCREEN_ID, "core"):
        raise HTTPException(status_code=404, detail="Only Group screen is supported.")
    clear_status()
    return {"ok": True, "status": "idle"}


@router.post("/groups/{group_id}/run")
async def trigger_group(group_id: str, background: BackgroundTasks) -> dict[str, Any]:
    """Run Group screen in the background (user-initiated only)."""
    if group_id.strip().lower() not in (GROUP_SCREEN_ID, "core"):
        raise HTTPException(status_code=404, detail="Only Group screen is supported.")
    group = get_screen_job_group(GROUP_SCREEN_ID)
    if group is None:
        raise HTTPException(status_code=400, detail="Group screen has no pairs configured.")
    start_group_run(group)
    run_ids = await create_group_screen_runs(GROUP_SCREEN_ID)
    background.add_task(_run_group_in_worker, GROUP_SCREEN_ID, run_ids)
    return {
        "status": "started",
        "group_id": GROUP_SCREEN_ID,
        "name": group.name,
        "pair_count": len(group.pairs),
        "pairs": [{"strategy": p.strategy, "market": p.market} for p in group.pairs],
    }
