"""Lightweight watchlist store (JSON file for the local single-user case).

Frontend also keeps the list in localStorage for zero-latency access; the
server store exists so watchlists survive browser resets, and so a future
multi-user deployment can swap this for a DB-backed version trivially."""
from __future__ import annotations

import json
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])

_FILE = Path(__file__).resolve().parent.parent.parent / "data" / "watchlist.json"
_FILE.parent.mkdir(parents=True, exist_ok=True)
_LOCK = Lock()


class WatchlistPayload(BaseModel):
    tickers: list[str]


def _read() -> list[str]:
    if not _FILE.exists():
        return []
    try:
        return list(json.loads(_FILE.read_text()))
    except Exception:
        return []


def _write(tickers: list[str]) -> None:
    with _LOCK:
        _FILE.write_text(json.dumps(tickers))


@router.get("")
def get_watchlist() -> dict[str, Any]:
    return {"tickers": _read()}


@router.put("")
def set_watchlist(payload: WatchlistPayload) -> dict[str, Any]:
    clean = []
    seen: set[str] = set()
    for t in payload.tickers:
        u = t.strip().upper()
        if u and u not in seen:
            seen.add(u)
            clean.append(u)
    _write(clean)
    return {"tickers": clean}
