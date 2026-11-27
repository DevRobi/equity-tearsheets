"""Cron-runnable fundamentals ingester.

Populates the local SQLite cache (``fundamentals_rows`` + ``tearsheet_cache``)
for whole market universes, completely decoupled from interactive use:

    python -m app.jobs.ingest_fundamentals --market sec
    python -m app.jobs.ingest_fundamentals --market intl          # every non-SEC market
    python -m app.jobs.ingest_fundamentals --market kr --limit 50
    python -m app.jobs.ingest_fundamentals --market all
    python -m app.jobs.ingest_fundamentals --forever

Once a market is ingested, /api/screener serves screens by filtering DB rows
(no SEC/Yahoo traffic) and tear sheets open from the DB cache.

Politeness:
  * SEC path runs a small concurrency pool (EDGAR fair-use is 10 req/s).
  * Yahoo paths run strictly serially with a jittered delay, exponential
    backoff per ticker, and a circuit breaker that aborts the market when
    too many consecutive tickers fail (rate-limit storm).
  * Tickers refreshed within --refresh-hours are skipped, so re-running the
    cron resumes where the last run left off.

A lock file prevents overlapping cron runs.
"""
from __future__ import annotations

import argparse
import asyncio
import fcntl
import logging
import random
import sys
import time
from pathlib import Path
from typing import Any

from ..config import settings
from ..db import init_db
from ..repository import (
    fundamentals_fresh_tickers,
    fundamentals_market_stats,
    record_ingest_result,
    tearsheet_tickers,
    upsert_fundamentals_row,
    upsert_tearsheet,
)
from ..routes.screener import (
    _row_for,
    _sanitize_json,
    universe_for_screener,
)
from ..routes.stock import _build_stock_payload
from ..sources.intl_universe_bundles import intl_listing_display_name
from ..sources.krx_universe import korea_krx_name_for_symbol
from ..sources.yf_international import (
    build_intl_stock_payload,
    intl_row_from_payload,
    yf_intl_region,
)

REST_MARKETS = ("hk", "sg", "in", "br", "mx", "id", "my")
YAHOO_MARKETS = ("kr", "jp", "ca", "eu", "otc") + REST_MARKETS
# Operational order: SEC first, named regional universes next, OTC, then the
# remaining financialdata.net-backed international directories.
ALL_MARKETS = ("sec",) + YAHOO_MARKETS

MARKET_SOURCE_DETAILS = {
    "sec": (
        "US SEC-listed; universe/fundamentals=SEC EDGAR; "
        "price=yfinance with Finnhub fallback"
    ),
    "kr": (
        "Korea (KOSPI/KOSDAQ/KONEX); universe=FinanceDataReader KRX "
        "+ financialdata.net/manual supplements; data=yfinance"
    ),
    "jp": (
        "Japan (Tokyo); universe=FinanceDataReader TSE "
        "+ financialdata.net/manual supplements; data=yfinance"
    ),
    "ca": (
        "Canada (TSX/TSXV); universe=official TSX directories "
        "+ financialdata.net/manual supplements; data=yfinance"
    ),
    "eu": (
        "Europe; universe=major European index/STOXX lists "
        "+ financialdata.net/manual supplements; data=yfinance"
    ),
    "otc": "US OTC; universe=financialdata.net + manual supplements; data=yfinance",
    "hk": "Hong Kong; universe=financialdata.net + manual supplements; data=yfinance",
    "sg": "Singapore; universe=financialdata.net + manual supplements; data=yfinance",
    "in": "India (NSE/BSE); universe=financialdata.net + manual supplements; data=yfinance",
    "br": "Brazil; universe=financialdata.net + manual supplements; data=yfinance",
    "mx": "Mexico; universe=financialdata.net + manual supplements; data=yfinance",
    "id": "Indonesia; universe=financialdata.net + manual supplements; data=yfinance",
    "my": "Malaysia; universe=financialdata.net + manual supplements; data=yfinance",
}

_SEC_ROW_TIMEOUT = 180.0
_SEC_SHEET_TIMEOUT = 240.0
_YAHOO_TICKER_TIMEOUT = 120.0
_YAHOO_ATTEMPTS = 3

log = logging.getLogger("valueline.ingest")


class IngestSummary:
    def __init__(self, market: str) -> None:
        self.market = market
        self.ok = 0
        self.failed = 0
        self.skipped_fresh = 0
        self.sheets = 0
        self.started = time.monotonic()
        self.aborted: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "market": self.market,
            "ok": self.ok,
            "failed": self.failed,
            "skipped_fresh": self.skipped_fresh,
            "sheets_warmed": self.sheets,
            "duration_sec": round(time.monotonic() - self.started, 1),
            "aborted": self.aborted,
        }


def _progress(summary: IngestSummary, done: int, total: int) -> None:
    elapsed = time.monotonic() - summary.started
    rate = done / elapsed if elapsed > 0 else 0.0
    eta_min = ((total - done) / rate / 60) if rate > 0 else float("inf")
    log.info(
        "[%s] %d/%d ok=%d failed=%d sheets=%d rate=%.2f/s eta=%.0fmin",
        summary.market, done, total, summary.ok, summary.failed,
        summary.sheets, rate, eta_min,
    )


# --------------------------------------------------------------------------- #
# SEC path: modest parallelism over EDGAR (+ Yahoo price helpers)
# --------------------------------------------------------------------------- #
async def _ingest_sec(
    todo: list[str],
    *,
    take_sheet_slot: Any,
    concurrency: int,
    delay: float,
    summary: IngestSummary,
) -> None:
    sem = asyncio.Semaphore(max(1, concurrency))
    done_count = 0
    lock = asyncio.Lock()

    async def one(ticker: str) -> None:
        nonlocal done_count
        async with sem:
            try:
                row = await asyncio.wait_for(_row_for(ticker), timeout=_SEC_ROW_TIMEOUT)
            except Exception as exc:  # noqa: BLE001 — record and move on
                row = None
                err = f"{type(exc).__name__}: {exc}"
            else:
                err = "no data (not in EDGAR / no facts)" if row is None else None

            if row is None:
                summary.failed += 1
                await record_ingest_result(ticker, "sec", ok=False, error=err)
            else:
                await upsert_fundamentals_row(ticker, "sec", _sanitize_json(dict(row)))
                if take_sheet_slot(ticker):
                    try:
                        payload = await asyncio.wait_for(
                            _build_stock_payload(ticker), timeout=_SEC_SHEET_TIMEOUT
                        )
                        await upsert_tearsheet(ticker, payload, market="sec")
                        summary.sheets += 1
                    except Exception as exc:  # noqa: BLE001 — sheet warm is best-effort
                        log.warning("[sec] %s sheet warm failed: %s", ticker, exc)
                summary.ok += 1
                await record_ingest_result(ticker, "sec", ok=True)

            if delay > 0:
                await asyncio.sleep(delay)
            async with lock:
                done_count += 1
                if done_count % 25 == 0 or done_count == len(todo):
                    _progress(summary, done_count, len(todo))

    await asyncio.gather(*(one(t) for t in todo))


# --------------------------------------------------------------------------- #
# Yahoo path: strictly serial, jittered delays, backoff, circuit breaker
# --------------------------------------------------------------------------- #
def _yahoo_fetch_sync(ticker: str, region: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """One Yahoo round-trip → (tear-sheet payload, screener row)."""
    payload = build_intl_stock_payload(ticker, region)  # type: ignore[arg-type]
    if not payload:
        return None, None
    row = intl_row_from_payload(ticker, payload)
    if region == "kr":
        nk = korea_krx_name_for_symbol(ticker)
        if nk:
            row["name_kr"] = nk
            row["name"] = nk
    elif region in ("jp", "ca", "eu"):
        nl = intl_listing_display_name(region, ticker)
        if nl:
            row["name_listing"] = nl
            row["name"] = nl
    return payload, row


async def _ingest_yahoo(
    market: str,
    todo: list[str],
    *,
    sheets: bool,
    delay: float,
    breaker: int,
    summary: IngestSummary,
) -> None:
    consecutive_failures = 0
    for idx, ticker in enumerate(todo, start=1):
        region = yf_intl_region(ticker) or ("otc" if market == "otc" else None)
        if region is None:
            summary.failed += 1
            await record_ingest_result(
                ticker, market, ok=False, error="no Yahoo region for symbol"
            )
            continue

        payload: dict[str, Any] | None = None
        row: dict[str, Any] | None = None
        last_err: str | None = None
        for attempt in range(_YAHOO_ATTEMPTS):
            try:
                payload, row = await asyncio.wait_for(
                    asyncio.to_thread(_yahoo_fetch_sync, ticker, region),
                    timeout=_YAHOO_TICKER_TIMEOUT,
                )
            except Exception as exc:  # noqa: BLE001
                last_err = f"{type(exc).__name__}: {exc}"
                payload = row = None
            if row is not None:
                break
            last_err = last_err or "empty payload"
            # Exponential backoff with jitter before retrying this ticker.
            await asyncio.sleep((2.0 * (2**attempt)) + random.uniform(0, 1.0))

        if row is None:
            summary.failed += 1
            consecutive_failures += 1
            log.warning(
                "[%s] %s failed (%d consecutive): %s",
                market, ticker, consecutive_failures, last_err,
            )
            await record_ingest_result(ticker, market, ok=False, error=last_err)
            if consecutive_failures >= breaker:
                summary.aborted = (
                    f"{consecutive_failures} consecutive failures — assuming Yahoo "
                    "rate limit; aborting this market (re-run later resumes)."
                )
                log.error("[%s] %s", market, summary.aborted)
                return
        else:
            consecutive_failures = 0
            await upsert_fundamentals_row(ticker, market, _sanitize_json(dict(row)))
            if sheets and payload is not None:
                await upsert_tearsheet(ticker, _sanitize_json(payload), market=market)
                summary.sheets += 1
            summary.ok += 1
            await record_ingest_result(ticker, market, ok=True)

        if idx % 25 == 0 or idx == len(todo):
            _progress(summary, idx, len(todo))
        # Jittered inter-ticker delay — the main Yahoo politeness control.
        await asyncio.sleep(delay + random.uniform(0, delay * 0.5))


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
async def ingest_market(
    market: str,
    *,
    limit: int | None,
    refresh_hours: float,
    sheets: str,
    sheet_budget: int,
    delay: float | None,
    concurrency: int,
    breaker: int,
) -> IngestSummary:
    summary = IngestSummary(market)
    universe = await universe_for_screener(market, None)
    if limit:
        universe = universe[:limit]
    fresh = await fundamentals_fresh_tickers(market, max_age_hours=refresh_hours)
    todo = [t for t in universe if t not in fresh]
    summary.skipped_fresh = len(universe) - len(todo)
    log.info(
        "[%s] universe=%d fresh-skip=%d todo=%d",
        market, len(universe), summary.skipped_fresh, len(todo),
    )
    if not todo:
        return summary

    if market == "sec":
        # SEC sheet warming is budgeted (Finnhub free tier can't take the whole
        # registry in one night). ``auto`` warms only tickers with NO cached
        # sheet yet — over a few nights the universe fills in, and the API's
        # stale-while-revalidate keeps warmed sheets instant forever after.
        # ``on`` re-warms regardless of cache state; ``off`` warms none.
        if sheets == "off":
            already_cached: set[str] = set()
            budget_left = 0
        else:
            already_cached = await tearsheet_tickers() if sheets == "auto" else set()
            budget_left = sheet_budget if sheet_budget > 0 else len(todo)

        def take_sheet_slot(ticker: str) -> bool:
            nonlocal budget_left
            if budget_left <= 0 or ticker in already_cached:
                return False
            budget_left -= 1
            return True

        await _ingest_sec(
            todo,
            take_sheet_slot=take_sheet_slot,
            concurrency=concurrency,
            delay=delay if delay is not None else 0.25,
            summary=summary,
        )
    else:
        # Sheets default ON for Yahoo markets: the row is derived from the full
        # payload anyway, so warming the tear sheet costs zero extra requests.
        warm_sheets = sheets != "off"
        await _ingest_yahoo(
            market,
            todo,
            sheets=warm_sheets,
            delay=delay if delay is not None else 2.0,
            breaker=breaker,
            summary=summary,
        )
    return summary


def _resolve_markets(arg: str) -> list[str]:
    sel = (arg or "sec").strip().lower()
    if sel == "all":
        return list(ALL_MARKETS)
    if sel == "intl":
        return list(YAHOO_MARKETS)
    out: list[str] = []
    for part in sel.split(","):
        part = part.strip()
        if not part:
            continue
        if part not in ALL_MARKETS:
            raise SystemExit(f"Unknown market '{part}'. Use {', '.join(ALL_MARKETS)}, intl, or all.")
        if part not in out:
            out.append(part)
    return out or ["sec"]


def _log_market_plan(markets: list[str]) -> None:
    log.info("market order: %s", " -> ".join(markets))
    for market in markets:
        log.info("[%s] sources: %s", market, MARKET_SOURCE_DETAILS[market])


def _acquire_lock(markets: list[str]) -> list[Any]:
    """Per-market locks: distinct markets (e.g. sec vs otc) run concurrently,
    but the same market can't be ingested by two processes at once.

    Returns the held file handles (keep them alive for the run's duration).
    """
    lock_dir = Path(settings.cache_path).parent
    lock_dir.mkdir(parents=True, exist_ok=True)
    handles: list[Any] = []
    for market in markets:
        fh = open(lock_dir / f"ingest_{market}.lock", "w")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            for h in handles:
                h.close()
            fh.close()
            raise SystemExit(
                f"An ingest run for market '{market}' is already in progress — exiting."
            )
        handles.append(fh)
    return handles


async def _main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Ingest market fundamentals into the local SQLite cache."
    )
    parser.add_argument(
        "--market", default=None,
        help=(
            "sec | kr | jp | ca | eu | otc | intl | all | comma list. "
            "Default: sec for one run, all for --forever."
        ),
    )
    parser.add_argument(
        "--forever",
        action="store_true",
        help=(
            "Repeat ordered sweeps forever. With no --market, runs "
            "sec -> kr -> jp -> ca -> eu -> otc -> remaining regions."
        ),
    )
    parser.add_argument(
        "--cycle-sleep",
        type=float,
        default=300.0,
        help="Seconds to sleep after a complete --forever sweep (default 300).",
    )
    parser.add_argument(
        "--parallel-sources",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "In --forever mode, run SEC beside one serial Yahoo lane "
            "(default: enabled; use --no-parallel-sources to disable)."
        ),
    )
    parser.add_argument("--limit", type=int, default=None, help="Cap tickers per market.")
    parser.add_argument(
        "--refresh-hours", type=float, default=20.0,
        help="Skip tickers refreshed within this window (resumable cron).",
    )
    parser.add_argument(
        "--sheets", choices=("auto", "on", "off"), default="auto",
        help=(
            "Warm tear sheets too. auto = Yahoo markets always (free), SEC only "
            "for tickers with no cached sheet yet (within --sheet-budget)."
        ),
    )
    parser.add_argument(
        "--sheet-budget", type=int, default=1500,
        help="Max SEC tear sheets to build per run (Finnhub politeness). 0 = unlimited.",
    )
    parser.add_argument(
        "--delay", type=float, default=None,
        help="Inter-ticker delay seconds (default 0.25 sec / 2.0 Yahoo).",
    )
    parser.add_argument(
        "--concurrency", type=int, default=3, help="Parallel workers (SEC only)."
    )
    parser.add_argument(
        "--breaker", type=int, default=12,
        help="Abort a Yahoo market after this many consecutive failures.",
    )
    ns = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    selected = ns.market or ("all" if ns.forever else "sec")
    markets = _resolve_markets(selected)
    _log_market_plan(markets)

    locks = _acquire_lock(markets)
    try:
        await init_db()

        async def run_market_sequence(sequence: list[str], cycle: int) -> None:
            for market in sequence:
                try:
                    summary = await ingest_market(
                        market,
                        limit=ns.limit,
                        refresh_hours=ns.refresh_hours,
                        sheets=ns.sheets,
                        sheet_budget=ns.sheet_budget,
                        delay=ns.delay,
                        concurrency=ns.concurrency,
                        breaker=ns.breaker,
                    )
                    stats = await fundamentals_market_stats(market)
                    log.info("[%s] done %s db=%s", market, summary.as_dict(), stats)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    if not ns.forever:
                        raise
                    log.exception(
                        "[cycle %d] [%s] market failed; continuing to the next market",
                        cycle,
                        market,
                    )

        cycle = 0
        while True:
            cycle += 1
            cycle_started = time.monotonic()
            log.info("[cycle %d] starting", cycle)
            yahoo_markets = [market for market in markets if market != "sec"]
            run_parallel = (
                ns.forever
                and ns.parallel_sources
                and "sec" in markets
                and bool(yahoo_markets)
            )
            if run_parallel:
                log.info(
                    "[cycle %d] source lanes: SEC || Yahoo (%s)",
                    cycle,
                    " -> ".join(yahoo_markets),
                )
                await asyncio.gather(
                    run_market_sequence(["sec"], cycle),
                    run_market_sequence(yahoo_markets, cycle),
                )
            else:
                await run_market_sequence(markets, cycle)

            elapsed = time.monotonic() - cycle_started
            log.info("[cycle %d] complete in %.1f seconds", cycle, elapsed)
            if not ns.forever:
                break
            sleep_seconds = max(0.0, ns.cycle_sleep)
            log.info(
                "[cycle %d] sleeping %.1f seconds before the next ordered sweep",
                cycle,
                sleep_seconds,
            )
            await asyncio.sleep(sleep_seconds)
    finally:
        for _lock in locks:
            _lock.close()


if __name__ == "__main__":
    asyncio.run(_main(sys.argv[1:]))
