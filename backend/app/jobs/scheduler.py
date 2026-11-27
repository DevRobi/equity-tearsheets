"""APScheduler wiring for periodic screen materialization.

In-process scheduler started from the FastAPI lifespan. For a multi-worker
deployment, run the scheduler in a single dedicated process (set
``SCHEDULER_ENABLED=false`` on the web workers and run the CLI worker instead).
"""
from __future__ import annotations

import datetime as dt
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from ..config import settings
from ..jobs.screen_groups import get_screen_job_group
from ..jobs.screen_groups_store import get_schedule_settings
from .screen_jobs import run_configured_screens

log = logging.getLogger("valueline.scheduler")

_scheduler: AsyncIOScheduler | None = None
_JOB_ID = "materialize_screens"


def _job_trigger():
    """Cron expression takes precedence over interval hours."""
    _, cron = get_schedule_settings()
    if cron:
        return CronTrigger.from_crontab(cron, timezone="UTC"), f"cron[{cron}]"
    hours = max(1, settings.screen_job_interval_hours)
    return IntervalTrigger(hours=hours, timezone="UTC"), f"every {hours}h"


def scheduler_status() -> dict[str, object]:
    """Snapshot for API / UI."""
    if _scheduler is None:
        return {"running": False, "jobs": []}
    jobs: list[dict[str, object]] = []
    for job in _scheduler.get_jobs():
        nxt = job.next_run_time
        jobs.append(
            {
                "id": job.id,
                "next_run": nxt.isoformat() if nxt else None,
            }
        )
    trigger, trigger_label = _job_trigger()
    _ = trigger  # used when scheduling; here for label only
    active_id, _ = get_schedule_settings()
    group = get_screen_job_group(active_id)
    return {
        "running": True,
        "jobs": jobs,
        "trigger": trigger_label,
        "active_group_id": active_id,
        "active_group_name": group.name if group else None,
    }


def start_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler

    sched = AsyncIOScheduler(timezone="UTC")
    trigger, trigger_label = _job_trigger()
    sched.add_job(
        run_configured_screens,
        trigger=trigger,
        id=_JOB_ID,
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    if settings.screen_job_run_on_start:
        sched.add_job(
            run_configured_screens,
            trigger="date",
            run_date=dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=20),
            id=f"{_JOB_ID}_initial",
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )
    sched.start()
    _scheduler = sched
    active_id, _ = get_schedule_settings()
    group = get_screen_job_group(active_id)
    log.info(
        "scheduler started: group=%s (%s) trigger=%s",
        active_id,
        group.name if group else "?",
        trigger_label,
    )
    return sched


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
