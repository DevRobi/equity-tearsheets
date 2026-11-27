"""The single scheduled batch: Group screen (strategy × market pairs)."""
from __future__ import annotations

from dataclasses import dataclass

GROUP_SCREEN_ID = "group_screen"


@dataclass(frozen=True)
class ScreenJobPair:
    strategy: str
    market: str


@dataclass(frozen=True)
class ScreenJobGroup:
    id: str
    name: str
    description: str
    suggested_cron: str
    pairs: tuple[ScreenJobPair, ...]


DEFAULT_GROUP_SCREEN = ScreenJobGroup(
    id=GROUP_SCREEN_ID,
    name="Group screen",
    description="Batch of strategy × market screens — run manually from the Screener page.",
    suggested_cron="",
    pairs=(
        ScreenJobPair("net_net", "sec"),
        ScreenJobPair("net_net", "kr"),
        ScreenJobPair("net_net", "jp"),
    ),
)


def get_screen_job_group(group_id: str | None = None) -> ScreenJobGroup | None:
    from .screen_groups_store import get_group_screen

    if group_id and group_id.strip().lower() not in ("", GROUP_SCREEN_ID, "core"):
        return None
    return get_group_screen()


def list_screen_job_groups() -> list[ScreenJobGroup]:
    from .screen_groups_store import get_group_screen

    g = get_group_screen()
    return [g] if g else []


def group_to_dict(group: ScreenJobGroup) -> dict[str, object]:
    from .screen_groups_store import group_to_dict as _to_dict

    return _to_dict(group)
