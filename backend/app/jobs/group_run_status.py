"""Persisted status for an in-flight or recently finished Group screen batch."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import settings
from .screen_groups import ScreenJobGroup, ScreenJobPair

log = logging.getLogger("valueline.group_run")

_STATUS_FILE = "group_screen_run_status.json"


def _path() -> Path:
    return settings.cache_path / _STATUS_FILE


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_status() -> dict[str, Any] | None:
    path = _path()
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else None
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("Could not read %s: %s", path, exc)
        return None


def _write_status(payload: dict[str, Any]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def ensure_group_run_started(group: ScreenJobGroup) -> dict[str, Any]:
    """Create run status, or return the in-flight batch without resetting progress."""
    existing = read_status()
    if (
        existing
        and existing.get("status") == "running"
        and existing.get("group_id") == group.id
        and int(existing.get("pair_count") or 0) == len(group.pairs)
    ):
        return existing
    return start_group_run(group)


def start_group_run(group: ScreenJobGroup) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": "running",
        "group_id": group.id,
        "group_name": group.name,
        "started_at": _now_iso(),
        "finished_at": None,
        "pair_count": len(group.pairs),
        "completed_count": 0,
        "pairs": [
            {"strategy": p.strategy, "market": p.market, "done": False, "error": None}
            for p in group.pairs
        ],
        "current": None,
        "current_market": None,
    }
    _write_status(payload)
    return payload


def set_current_pair(strategy: str, market: str) -> None:
    status = read_status()
    if not status or status.get("status") != "running":
        return
    status["current"] = {"strategy": strategy, "market": market}
    status["current_market"] = None
    _write_status(status)


def set_current_market(market: str, pairs: list[ScreenJobPair] | tuple[ScreenJobPair, ...]) -> None:
    status = read_status()
    if not status or status.get("status") != "running":
        return
    status["current"] = None
    status["current_market"] = {
        "market": market,
        "pairs": [{"strategy": p.strategy, "market": p.market} for p in pairs],
    }
    _write_status(status)


def complete_pair(strategy: str, market: str, *, error: str | None = None) -> None:
    status = read_status()
    if not status:
        return
    strategy = strategy.strip().lower()
    market = market.strip().lower()
    for item in status.get("pairs") or []:
        if (
            isinstance(item, dict)
            and item.get("strategy") == strategy
            and item.get("market") == market
        ):
            item["done"] = True
            item["error"] = error
            break
    status["completed_count"] = sum(
        1 for item in (status.get("pairs") or []) if isinstance(item, dict) and item.get("done")
    )
    current = status.get("current")
    if (
        isinstance(current, dict)
        and current.get("strategy") == strategy
        and current.get("market") == market
    ):
        status["current"] = None
    current_market = status.get("current_market")
    if isinstance(current_market, dict):
        current_pairs = {
            (str(item.get("strategy") or ""), str(item.get("market") or ""))
            for item in (current_market.get("pairs") or [])
            if isinstance(item, dict)
        }
        if current_pairs:
            remaining = [
                item
                for item in (status.get("pairs") or [])
                if (
                    isinstance(item, dict)
                    and (str(item.get("strategy") or ""), str(item.get("market") or ""))
                    in current_pairs
                    and not item.get("done")
                )
            ]
            if not remaining:
                status["current_market"] = None
    _write_status(status)


def finish_group_run(*, failed: bool = False) -> None:
    status = read_status()
    if not status:
        return
    status["status"] = "failed" if failed else "complete"
    status["finished_at"] = _now_iso()
    status["current"] = None
    status["current_market"] = None
    _write_status(status)


def clear_status() -> None:
    path = _path()
    if path.is_file():
        try:
            path.unlink()
        except OSError as exc:
            log.warning("Could not remove %s: %s", path, exc)
