"""Saved screener runs store.

The frontend keeps a local cache for speed, but this JSON-backed server store
is the durable single-user database for completed screens.
"""
from __future__ import annotations

import json
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/screens", tags=["screens"])

_FILE = Path(__file__).resolve().parent.parent.parent / "data" / "screens.json"
_FILE.parent.mkdir(parents=True, exist_ok=True)
_LOCK = Lock()
_MAX_SCREENS = 200


class SavedScreenPayload(BaseModel):
    id: str
    label: str
    params: dict[str, Any] = Field(default_factory=dict)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    startedAt: int
    finishedAt: int | None = None
    universeSize: int | None = None
    scannedSize: int | None = None
    savedAt: int | None = None


def _read() -> list[dict[str, Any]]:
    if not _FILE.exists():
        return []
    try:
        raw = json.loads(_FILE.read_text())
        if not isinstance(raw, list):
            return []
        return [screen for screen in raw if isinstance(screen, dict)]
    except Exception:
        return []


def _write(screens: list[dict[str, Any]]) -> None:
    with _LOCK:
        tmp = _FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(screens, ensure_ascii=False, separators=(",", ":")))
        tmp.replace(_FILE)


def _clean_screen(screen: SavedScreenPayload) -> dict[str, Any]:
    data = screen.model_dump()
    data["id"] = data["id"].strip()
    data["label"] = data["label"].strip() or "Saved screen"
    if not data["id"]:
        raise HTTPException(status_code=400, detail="Screen id is required")
    return data


@router.get("")
def list_screens() -> dict[str, Any]:
    return {"screens": _read()}


@router.post("")
def save_screen(payload: SavedScreenPayload) -> dict[str, Any]:
    screen = _clean_screen(payload)
    screens = [existing for existing in _read() if existing.get("id") != screen["id"]]
    screens.insert(0, screen)
    screens = screens[:_MAX_SCREENS]
    _write(screens)
    return {"screen": screen, "screens": screens}


@router.delete("/{screen_id}")
def delete_screen(screen_id: str) -> dict[str, Any]:
    screens = [screen for screen in _read() if screen.get("id") != screen_id]
    _write(screens)
    return {"screens": screens}
