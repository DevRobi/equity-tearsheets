# Local fundamentals database (fast screens & sheets)

The screener and tear sheets read from a local SQLite cache
(`backend/data/valueline.db`) so interactive use never re-queries SEC EDGAR or
Yahoo Finance. A cron job — fully decoupled from the app — keeps the cache
fresh.

## How it works

| Table | What | Who writes it |
|---|---|---|
| `fundamentals_rows` | One screener row per (ticker, market) — every filterable metric | ingest cron + live scans (write-through) |
| `tearsheet_cache` | Full tear-sheet payload per ticker | ingest cron + first sheet view |
| `ingest_state` | Per-ticker attempt/success bookkeeping (resumable cron) | ingest cron |

* **Screens**: `/api/screener` (stream + batch) serves any market with ingested
  rows straight from SQLite — filtering ~10k rows takes milliseconds. Markets
  with no rows yet fall back to the old live scan (and their computed rows are
  written through to the DB). Pass `live=true` to force a live scan.
* **Sheets**: `/api/stock/{ticker}` already serves DB-first (6h freshness for
  the embedded quote); the cron can pre-warm sheets so even first views are
  instant.
* **Markets**: `sec` (NASDAQ/NYSE/etc. via SEC EDGAR), then the Yahoo-backed
  markets `kr`, `jp`, `ca`, `eu`, `otc`, `hk`, `sg`, `in`, `br`, `mx`, `id`,
  and `my`.

## Universe sources

* **SEC** — the EDGAR registry (`universe.txt` → `__ALL_SEC__`). Untouched.
* **Korea** — FinanceDataReader `StockListing("KRX")`, plus the
  financialdata.net directory and manual supplements.
* **Japan** — FinanceDataReader `StockListing("TSE")`, plus the
  financialdata.net directory and manual supplements.
* **Canada** — the official TSX and TSX Venture company-directory endpoints,
  converted to Yahoo's `.TO` and `.V` symbols, plus the financialdata.net
  directory and manual supplements.
* **Europe** — major European index/STOXX constituent lists, plus the
  financialdata.net directory and manual supplements.
* **OTC** — the financialdata.net `otc-symbols` directory **+** manual
  `universe_otc.txt`.
* **Rest** — financialdata.net's international directory supplies Hong Kong,
  Singapore, India, Brazil, Mexico, Indonesia, and Malaysia.

financialdata.net is configured via `FINANCIALDATA_API_KEY` in `.env`. It is a
**best-effort, additive** source: if the key is unset or the subscription is
inactive, the directory simply contributes nothing and the other sources stand.
The endpoints require the (free) subscription to be **activated** on the
financialdata.net account — until then they return "no active subscriptions"
and are ignored. Symbol lists are cached 24h. Directory suffixes that do not
map to one of the supported markets are ignored.

Ticker discovery is separate from stock-data retrieval. financialdata.net,
FinanceDataReader, TSX, and the European lists choose which symbols to process.
The non-SEC price and financial payloads currently come from `yfinance`. SEC
fundamentals come from EDGAR, with price helpers from yfinance/Finnhub.

## Running the ingester

```sh
cd backend
.venv/bin/python -m app.jobs.ingest_fundamentals --market sec          # all SEC names, rows only
.venv/bin/python -m app.jobs.ingest_fundamentals --market sec --sheets on   # also pre-warm tear sheets
.venv/bin/python -m app.jobs.ingest_fundamentals --market intl         # every non-SEC market
.venv/bin/python -m app.jobs.ingest_fundamentals --market kr --limit 100    # trial run
.venv/bin/python -m app.jobs.ingest_fundamentals --forever             # ordered all-market daemon
```

From the repository root, the one-call version is:

```sh
make ingest-forever
```

`--forever` defaults to this order:

```text
sec -> kr -> jp -> ca -> eu -> otc -> hk -> sg -> in -> br -> mx -> id -> my
```

One process holds the ingest lock and starts two source lanes by default:

```text
SEC
Yahoo: kr -> jp -> ca -> eu -> otc -> hk -> sg -> in -> br -> mx -> id -> my
```

The lanes fetch concurrently, while the Yahoo markets remain serial to avoid
multiplying Yahoo's undocumented rate limit. SQLite runs in WAL mode with a
30-second busy timeout; it still serializes each short commit, but one lane can
wait instead of failing immediately when the other is writing. Each successful
ticker is upserted immediately. Rows newer than `--refresh-hours` (20 hours by
default) are skipped, so a new cycle works on stale or previously failed
tickers rather than re-fetching everything. A market-level exception is logged
and the daemon moves to the next market. Yahoo's per-market circuit breaker
also prevents one rate-limit storm from blocking the rest of the sweep. After
both lanes finish, the process sleeps for `--cycle-sleep` (300 seconds by
default) and starts again. Stop it with Ctrl-C or the service manager's normal
termination signal.

Run `--forever` once under a terminal multiplexer, `launchd`, or another
service manager. Do not put it on a repeating cron schedule; later cron
invocations would find the lifetime lock and exit.

Key flags:

* `--refresh-hours 20` (default) — tickers refreshed within the window are
  skipped, so interrupted runs **resume** instead of restarting.
* `--sheets auto|on|off` — `auto` warms sheets for Yahoo markets always (zero
  extra requests: the row is derived from the full payload) and, for SEC, only
  tickers with **no cached sheet yet**, capped by `--sheet-budget` (default
  1500/run for Finnhub politeness). Over a few nights the whole registry fills
  in. Sheets are served stale-while-revalidate: any cached sheet returns
  instantly and refreshes itself in the background when older than 6h, so a
  sheet only ever loads slowly on its very first build.
* `--delay` — inter-ticker politeness delay (default 0.25s SEC, 2.0s±jitter
  Yahoo). Yahoo markets run strictly serially with exponential backoff and a
  circuit breaker (`--breaker 12`): after 12 consecutive failures the market
  aborts (assumed rate-limit storm) and the next run resumes where it stopped.
* A lock file prevents overlapping runs (a second invocation exits cleanly).
* `--cycle-sleep 300` controls the pause between complete `--forever` sweeps.
* `--no-parallel-sources` restores fully serial market execution.

## Cron setup

```sh
crontab -e
```

```cron
# Nightly SEC refresh at 02:30, Yahoo markets at 05:30
30 2 * * *  /path/to/equity-tearsheets/backend/scripts/ingest_fundamentals.sh --market sec  >> /path/to/equity-tearsheets/backend/logs/ingest_sec.log 2>&1
30 5 * * *  /path/to/equity-tearsheets/backend/scripts/ingest_fundamentals.sh --market intl >> /path/to/equity-tearsheets/backend/logs/ingest_intl.log 2>&1
```

Notes:

* The full SEC registry is ~10k tickers; expect a first run of several hours
  (it streams along politely). Later runs only touch stale tickers.
* Avoid scheduling Yahoo ingests while you're actively running live Yahoo
  scans in the app — there is no cross-process rate limiter.
* On macOS, cron jobs need Full Disk Access for the binary running them if the
  repo lives in a protected folder; alternatively use `launchd`.
