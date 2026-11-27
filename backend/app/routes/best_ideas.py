"""Best ideas: pooled highest-conviction 13F holdings of selected managers, plus NEW/ADD moves."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ..sources import best_ideas as bi

router = APIRouter(prefix="/api/best-ideas", tags=["best-ideas"])


@router.get("")
async def get_best_ideas() -> dict[str, Any]:
    return await bi.best_ideas()


@router.post("/refresh")
async def refresh_best_ideas() -> dict[str, Any]:
    """Check EDGAR for newer 13F filings and rebuild every manager's portfolio."""
    return await bi.refresh()


@router.get("/{slug}")
async def get_manager(slug: str) -> dict[str, Any]:
    portfolio = await bi.get_portfolio(slug)
    if portfolio is None:
        raise HTTPException(status_code=404, detail=f"Unknown manager: {slug}")
    return portfolio
