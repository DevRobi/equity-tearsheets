"""Persisted Group screen — one batch of strategy × market pairs."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from ..config import settings
from .screen_groups import (
    DEFAULT_GROUP_SCREEN,
    GROUP_SCREEN_ID,
    ScreenJobGroup,
    ScreenJobPair,
)

log = logging.getLogger("valueline.screen_groups")

_STORE_FILE = "scheduled_screen_groups.json"


def _store_path() -> Path:
    return settings.cache_path / _STORE_FILE


def _pair_from_dict(raw: dict[str, Any]) -> ScreenJobPair | None:
    strategy = str(raw.get("strategy") or "").strip().lower()
    market = str(raw.get("market") or "").strip().lower()
    if not strategy or not market:
        return None
    return ScreenJobPair(strategy=strategy, market=market)


def _default_group_entry() -> dict[str, Any]:
    g = DEFAULT_GROUP_SCREEN
    return {
        "id": GROUP_SCREEN_ID,
        "name": g.name,
        "description": g.description,
        "pairs": [{"strategy": p.strategy, "market": p.market} for p in g.pairs],
    }


def _default_store() -> dict[str, Any]:
    return {
        "active_group_id": GROUP_SCREEN_ID,
        "groups": [_default_group_entry()],
    }


def _normalize_store(store: dict[str, Any]) -> dict[str, Any]:
    """Collapse legacy multi-group files into the single Group screen."""
    seen: set[tuple[str, str]] = set()
    pairs: list[dict[str, str]] = []
    name = DEFAULT_GROUP_SCREEN.name
    description = DEFAULT_GROUP_SCREEN.description

    for raw in store.get("groups") or []:
        if not isinstance(raw, dict):
            continue
        if str(raw.get("id") or "").lower() == GROUP_SCREEN_ID:
            name = str(raw.get("name") or name).strip()[:120]
            description = str(raw.get("description") or description).strip()[:500]
        for item in raw.get("pairs") or []:
            if not isinstance(item, dict):
                continue
            p = _pair_from_dict(item)
            if p is None:
                continue
            key = (p.strategy, p.market)
            if key in seen:
                continue
            seen.add(key)
            pairs.append({"strategy": p.strategy, "market": p.market})

    if not pairs:
        pairs = [
            {"strategy": p.strategy, "market": p.market} for p in DEFAULT_GROUP_SCREEN.pairs
        ]

    return {
        "active_group_id": GROUP_SCREEN_ID,
        "groups": [
            {
                "id": GROUP_SCREEN_ID,
                "name": name,
                "description": description,
                "pairs": pairs,
            }
        ],
    }


def load_store() -> dict[str, Any]:
    path = _store_path()
    if not path.is_file():
        store = _default_store()
        save_store(store)
        return store
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            store = _normalize_store(raw)
            if store != raw:
                save_store(store)
            return store
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("Could not read %s: %s — using defaults", path, exc)
    store = _default_store()
    save_store(store)
    return store


def save_store(store: dict[str, Any]) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = _normalize_store(store)
    path.write_text(json.dumps(normalized, indent=2), encoding="utf-8")


def get_schedule_settings() -> tuple[str, str]:
    """Returns group id only; Group screen is not scheduled automatically."""
    return GROUP_SCREEN_ID, ""


def _group_from_entry(raw: dict[str, Any]) -> ScreenJobGroup | None:
    pairs: list[ScreenJobPair] = []
    for item in raw.get("pairs") or []:
        if isinstance(item, dict):
            p = _pair_from_dict(item)
            if p is not None:
                pairs.append(p)
    if not pairs:
        return None
    return ScreenJobGroup(
        id=GROUP_SCREEN_ID,
        name=str(raw.get("name") or DEFAULT_GROUP_SCREEN.name).strip()[:120],
        description=str(raw.get("description") or "").strip()[:500],
        suggested_cron="",
        pairs=tuple(pairs),
    )


def get_group_screen() -> ScreenJobGroup:
    store = load_store()
    for raw in store.get("groups") or []:
        if isinstance(raw, dict) and str(raw.get("id") or "").lower() == GROUP_SCREEN_ID:
            g = _group_from_entry(raw)
            if g is not None:
                return g
    store = _default_store()
    save_store(store)
    return _group_from_entry(store["groups"][0]) or DEFAULT_GROUP_SCREEN


def get_group(group_id: str) -> ScreenJobGroup | None:
    if group_id.strip().lower() in ("", GROUP_SCREEN_ID, "core"):
        return get_group_screen()
    return None


def group_to_dict(group: ScreenJobGroup) -> dict[str, object]:
    return {
        "id": group.id,
        "name": group.name,
        "description": group.description,
        "pairs": [{"strategy": p.strategy, "market": p.market} for p in group.pairs],
        "pair_count": len(group.pairs),
    }


def list_groups_payload() -> list[dict[str, object]]:
    return [group_to_dict(get_group_screen())]


def group_payload() -> dict[str, object]:
    return group_to_dict(get_group_screen())


def _save_group_screen(pairs: list[dict[str, str]]) -> ScreenJobGroup:
    store = load_store()
    entry = dict(store["groups"][0]) if store.get("groups") else _default_group_entry()
    entry["pairs"] = pairs
    store["groups"] = [entry]
    store["active_group_id"] = GROUP_SCREEN_ID
    save_store(store)
    g = _group_from_entry(entry)
    if g is None:
        raise ValueError("Group screen must include at least one strategy × market pair.")
    return g


def add_pair(_group_id: str, strategy: str, market: str) -> tuple[ScreenJobGroup, bool]:
    """Add a pair. Returns (group, added) where added is False if already present."""
    g = get_group_screen()
    pairs = [{"strategy": p.strategy, "market": p.market} for p in g.pairs]
    strategy = strategy.strip().lower()
    market = market.strip().lower()
    if not strategy or not market:
        raise ValueError("Strategy and market are required.")
    if any(p["strategy"] == strategy and p["market"] == market for p in pairs):
        return g, False
    pairs.append({"strategy": strategy, "market": market})
    return _save_group_screen(pairs), True


def remove_pair(_group_id: str, strategy: str, market: str) -> ScreenJobGroup:
    g = get_group_screen()
    strategy = strategy.strip().lower()
    market = market.strip().lower()
    pairs = [
        {"strategy": p.strategy, "market": p.market}
        for p in g.pairs
        if not (p.strategy == strategy and p.market == market)
    ]
    if len(pairs) == len(g.pairs):
        raise ValueError("Pair not found in Group screen.")
    if not pairs:
        raise ValueError("Group screen must keep at least one pair.")
    return _save_group_screen(pairs)


def upsert_group(**_kwargs: object) -> ScreenJobGroup:
    raise ValueError("Only Group screen is supported. Use add/remove pair endpoints.")


def delete_group(_group_id: str) -> None:
    raise ValueError("Group screen cannot be deleted.")
