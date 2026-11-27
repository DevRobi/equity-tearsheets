"""Superinvestor portfolios (SEC 13F-HR) endpoints.

Exposes a curated set of value investors and their latest reported holdings,
read straight from EDGAR. Results are cached, so the frontend can show a
"Superinvestors" strategy without re-fetching filings on every view.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ..sources import superinvestors as si

router = APIRouter(prefix="/api/superinvestors", tags=["superinvestors"])


@router.get("")
async def list_superinvestors() -> dict[str, Any]:
    return {"investors": si.list_investors(), "refreshed_at": si.last_refreshed_at()}


@router.post("/refresh")
async def refresh_superinvestors() -> dict[str, Any]:
    """Re-pull every investor's latest 13F from EDGAR and rebuild their portfolio."""
    return await si.refresh_all()


@router.get("/{slug}")
async def get_superinvestor(slug: str) -> dict[str, Any]:
    portfolio = await si.get_portfolio(slug)
    if portfolio is None:
        raise HTTPException(status_code=404, detail=f"Unknown investor: {slug}")
    return portfolio
