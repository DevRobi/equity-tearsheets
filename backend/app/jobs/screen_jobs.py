"""Materialize screener results into the database.

A run resolves the universe for a market, scans it through the existing
screener pipeline, applies the strategy's filters, and stores the passing
rows as a :class:`ScreenRun`. The frontend then reads stored rows instead of
re-running the scan on every visit.
"""
from __future__ import annotations

import logging

from ..config import settings
from .group_run_status import (
    complete_pair,
    ensure_group_run_started,
    finish_group_run,
    set_current_market,
    set_current_pair,
)
from .screen_groups import GROUP_SCREEN_ID, ScreenJobPair, get_screen_job_group
from ..repository import (
    complete_screen_run,
    create_screen_run,
    fail_screen_run,
    prune_screen_runs,
)
from ..routes.screener import (
    _gather_rows,
    _normalize_screener_country,
    _sanitize_json,
    universe_for_screener,
)
from ..strategies import get as get_strategy

log = logging.getLogger("valueline.jobs")


def _error_text(exc: Exception) -> str:
    detail = getattr(exc, "detail", None)
    if detail:
        return str(detail)
    return str(exc) or exc.__class__.__name__


async def _scan_market_rows(
    market: str,
    *,
    limit: int,
) -> tuple[list[dict[str, object]], int, int]:
    universe = await universe_for_screener(market, None)
    total = len(universe)
    scan_list = universe[:limit]
    rows = await _gather_rows(scan_list, market=market)
    return rows, total, len(scan_list)


def _strategy_matches(strategy_slug: str, rows: list[dict[str, object]]) -> list[dict[str, object]]:
    strategy = get_strategy(strategy_slug)
    if strategy is None:
        raise ValueError(f"Unknown strategy '{strategy_slug}'")
    matches = [
        _sanitize_json(dict(row))
        for row in rows
        if strategy.passes_filters(row, overrides={})
    ]
    matches.sort(key=lambda r: str(r.get("ticker") or ""))
    return matches


async def _store_screen_from_rows(
    strategy_slug: str,
    market: str,
    *,
    rows: list[dict[str, object]],
    universe_size: int,
    scanned_size: int,
    limit: int,
    source: str,
    run_id: int | None = None,
) -> dict[str, object]:
    strategy = get_strategy(strategy_slug)
    if strategy is None:
        error = f"Unknown strategy '{strategy_slug}'"
        if run_id is not None:
            await fail_screen_run(run_id, error=error)
        log.warning("Unknown strategy %r; skipping", strategy_slug)
        return {
            "run_id": run_id,
            "strategy": strategy_slug,
            "market": market,
            "skipped": "unknown_strategy",
            "error": error,
        }

    if run_id is None:
        run_id = await create_screen_run(
            strategy_slug,
            market,
            params={"limit": limit, "source": source},
        )
    log.info("screen run %s started: %s/%s", run_id, strategy_slug, market)

    try:
        matches = _strategy_matches(strategy_slug, rows)
        await complete_screen_run(
            run_id,
            rows=matches,
            universe_size=universe_size,
            scanned_size=scanned_size,
        )
        await prune_screen_runs(strategy_slug, market, keep=5)
        log.info(
            "screen run %s complete: %s/%s — %d matches of %d scanned",
            run_id,
            strategy_slug,
            market,
            len(matches),
            scanned_size,
        )
        return {
            "run_id": run_id,
            "strategy": strategy_slug,
            "market": market,
            "matches": len(matches),
            "scanned": scanned_size,
            "universe": universe_size,
        }
    except Exception as exc:  # noqa: BLE001 - record and continue
        log.exception("screen run %s failed: %s/%s", run_id, strategy_slug, market)
        error = _error_text(exc)
        await fail_screen_run(run_id, error=error)
        return {"run_id": run_id, "strategy": strategy_slug, "market": market, "error": error}


async def run_and_store_screen(
    strategy_slug: str,
    market: str,
    *,
    limit: int | None = None,
) -> dict[str, object]:
    """Run one (strategy, market) screen and persist the result.

    Returns a small summary dict; never raises (failures are recorded on the
    run row) so a scheduler loop can continue to the next combination.
    """
    market = _normalize_screener_country(market)
    limit = limit or settings.screen_job_limit

    strategy = get_strategy(strategy_slug)
    if strategy is None:
        log.warning("Unknown strategy %r; skipping", strategy_slug)
        return {"strategy": strategy_slug, "market": market, "skipped": "unknown_strategy"}

    run_id = await create_screen_run(
        strategy_slug,
        market,
        params={"limit": limit, "source": "job"},
    )
    try:
        rows, universe_size, scanned_size = await _scan_market_rows(market, limit=limit)
        return await _store_screen_from_rows(
            strategy_slug,
            market,
            rows=rows,
            universe_size=universe_size,
            scanned_size=scanned_size,
            limit=limit,
            source="job",
            run_id=run_id,
        )
    except Exception as exc:  # noqa: BLE001 - record and continue
        log.exception("screen run %s failed: %s/%s", run_id, strategy_slug, market)
        error = _error_text(exc)
        await fail_screen_run(run_id, error=error)
        return {
            "run_id": run_id,
            "strategy": strategy_slug,
            "market": market,
            "error": error,
        }


async def create_group_screen_runs(group_id: str) -> dict[tuple[str, str], int]:
    """Create visible running rows for every valid pair in a group."""
    group = get_screen_job_group(group_id)
    if group is None:
        return {}

    limit = settings.screen_job_limit
    run_ids: dict[tuple[str, str], int] = {}
    for pair in group.pairs:
        try:
            market = _normalize_screener_country(pair.market)
        except Exception:
            continue
        key = (pair.strategy, market)
        if key in run_ids:
            continue
        run_ids[key] = await create_screen_run(
            pair.strategy,
            market,
            params={"limit": limit, "source": "group"},
        )
    return run_ids


async def run_screen_group(
    group_id: str,
    *,
    precreated_run_ids: dict[tuple[str, str], int] | None = None,
) -> list[dict[str, object]]:
    """Run every (strategy, market) pair, sharing one scan per market."""
    group = get_screen_job_group(group_id)
    if group is None:
        log.warning("Unknown screen job group %r", group_id)
        return [{"group": group_id, "skipped": "unknown_group"}]

    log.info(
        "screen group %s (%s): %d pair(s)",
        group.id,
        group.name,
        len(group.pairs),
    )
    ensure_group_run_started(group)
    results: list[dict[str, object]] = []
    failed = False
    try:
        limit = settings.screen_job_limit
        run_ids = dict(precreated_run_ids or {})
        market_pairs: dict[str, list[ScreenJobPair]] = {}
        for pair in group.pairs:
            try:
                market = _normalize_screener_country(pair.market)
            except Exception as exc:  # noqa: BLE001 - config/reporting path
                failed = True
                err = _error_text(exc)
                complete_pair(pair.strategy, pair.market, error=err)
                results.append(
                    {
                        "group": group.id,
                        "strategy": pair.strategy,
                        "market": pair.market,
                        "error": err,
                    }
                )
                continue
            if (pair.strategy, market) not in run_ids:
                run_ids[(pair.strategy, market)] = await create_screen_run(
                    pair.strategy,
                    market,
                    params={"limit": limit, "source": "group"},
                )
            market_pairs.setdefault(market, []).append(
                ScreenJobPair(pair.strategy, market)
            )

        for market, pairs in market_pairs.items():
            set_current_market(market, pairs)
            try:
                rows, universe_size, scanned_size = await _scan_market_rows(
                    market,
                    limit=limit,
                )
            except Exception as exc:  # noqa: BLE001 - mark this market's pairs and continue
                failed = True
                err = _error_text(exc)
                log.exception("screen group %s market scan failed: %s", group.id, market)
                for pair in pairs:
                    run_id = run_ids.get((pair.strategy, pair.market))
                    if run_id is not None:
                        await fail_screen_run(run_id, error=err)
                    complete_pair(pair.strategy, pair.market, error=err)
                    results.append(
                        {
                            "group": group.id,
                            "run_id": run_id,
                            "strategy": pair.strategy,
                            "market": pair.market,
                            "error": err,
                        }
                    )
                continue

            log.info(
                "screen group %s scanned %s once for %d pair(s): %d rows from %d tickers",
                group.id,
                market,
                len(pairs),
                len(rows),
                scanned_size,
            )
            for pair in pairs:
                set_current_pair(pair.strategy, pair.market)
                summary = await _store_screen_from_rows(
                    pair.strategy,
                    pair.market,
                    rows=rows,
                    universe_size=universe_size,
                    scanned_size=scanned_size,
                    limit=limit,
                    source="group",
                    run_id=run_ids.get((pair.strategy, pair.market)),
                )
                summary["group"] = group.id
                err = summary.get("error")
                if isinstance(err, str) and err:
                    failed = True
                complete_pair(
                    pair.strategy,
                    pair.market,
                    error=str(err) if err else None,
                )
                results.append(summary)
    except Exception:
        failed = True
        raise
    finally:
        finish_group_run(failed=failed)
    return results


async def run_configured_screens() -> list[dict[str, object]]:
    """Run Group screen (the single scheduled batch)."""
    if get_screen_job_group(GROUP_SCREEN_ID) is not None:
        return await run_screen_group(GROUP_SCREEN_ID)
    return []


def pairs_from_legacy_settings() -> list[tuple[str, str]]:
    """Build (strategy, market) pairs from comma-separated env settings."""
    out: list[tuple[str, str]] = []
    for strategy_slug in settings.screen_job_strategy_list:
        for market in settings.screen_job_market_list:
            out.append((strategy_slug, market))
    return out
