# Equity Tear Sheets

A self-hosted, Value Line-style tear sheet built from SEC filings (the UI is branded DevenIQ; locally I call it ValueLine). Not affiliated with Value Line, Inc.

> **Live snapshot:** [https://devrobi.github.io/demo/tearsheets/](https://devrobi.github.io/demo/tearsheets/) (the real frontend on frozen data, no backend needed) · **All projects:** [https://devrobi.github.io](https://devrobi.github.io)

A tear-sheet app for long-term investors.  Pull any US-listed ticker and get
the ratios, quality signals, and decision context needed to make a
five-minute go/no-go call — in the style of Li Lu, Buffett, and Munger.

## Design principles

1. **SEC EDGAR is the source of truth for fundamentals.**  Every revenue,
   margin, and balance-sheet number is computed from XBRL facts in the
   filer's 10-K/10-Q, not from third-party vendors.  This avoids the
   subtle-but-meaningful disagreements between Bloomberg, Yahoo, and others.
2. **Market data is what it is.**  Prices, 52-week range, and quotes come
   from Finnhub (free tier) or yfinance.  We don't pretend these are
   ground-truth data.
3. **Opinionated, not prescriptive.**  Quality scores, moat heuristics,
   and DCF outputs are labelled as heuristics.  They narrow a search — they
   don't replace reading the 10-K.
4. **Pluggable investor strategies.**  Each screening philosophy (Li Lu,
   Buffett, Munger, Greenblatt, Lynch, Graham, dividend-growth) is a tiny
   self-contained module.  Dropping in another strategy is ~30 lines.

## Architecture

```
├── backend/         FastAPI (Python 3.11+)
│   └── app/
│       ├── sources/         SEC EDGAR, Finnhub, yfinance clients
│       ├── metrics/         Ratio calculations (valuation, margins, returns, quality, growth)
│       ├── analysis/        Li Lu lens: ROIC/FCF trends, moat, capital alloc, DCF, reverse DCF
│       ├── strategies/      Pluggable screener strategies
│       ├── routes/          FastAPI route handlers
│       ├── cache.py         Disk cache (diskcache)
│       └── main.py          App entry
└── frontend/        Next.js 14 (App Router, TypeScript, Tailwind, Recharts)
    └── src/
        ├── app/             Pages: /, /stock/[ticker], /screener, /watchlist
        ├── components/      UI components (tear sheet cards, charts, nav)
        └── lib/             API client, formatters, watchlist store (Zustand)
```

## Getting started

### 1. Dependencies

You need Python 3.11+, Node 20+, and a Finnhub API key (free tier):
https://finnhub.io/register

```bash
make install
```

### 2. Configure

```bash
cp backend/.env.example backend/.env
cp frontend/.env.local.example frontend/.env.local
```

Edit `backend/.env` and set:
- `SEC_USER_AGENT` — your name + email, required by SEC EDGAR's fair-access
  policy (e.g. `"Jane Doe jane@example.com"`).
- `FINNHUB_API_KEY` — your Finnhub free-tier key.  Optional; the app still
  works without it but quote data and peers will be missing.

### 3. Run

```bash
make dev
```

- Backend: http://localhost:8001  (OpenAPI at `/docs`)
- Frontend: http://localhost:3000

Other ports: `make dev BACKEND_PORT=8100 FRONTEND_PORT=3100` (the Makefile
passes the matching `API_BASE_URL` / `NEXT_PUBLIC_API_BASE` to Next.js).

Tests: `make test` (pytest, backend).

Or run them separately:

```bash
make dev-backend     # backend only
make dev-frontend    # frontend only
```

Visit http://localhost:3000/stock/NVDA.  First load for a ticker fetches
from SEC EDGAR and takes 2-4 seconds; subsequent loads are instant (cache).

## Key ratios (all from SEC filings)

**Valuation** P/E · PEG · P/FCF · P/Book · P/Sales · EV/EBITDA · EV/EBIT · EV/FCF · EV/Sales · Earnings yield · FCF yield · Dividend yield

**Margins (TTM)** Gross · EBITDA · EBIT · Net · FCF

**Returns on capital** ROIC · ROCE · ROE · ROA · Asset turnover

**Earnings quality** FCF/Net Income · SBC/Net Income · SBC/Revenue · Capex/D&A

**Growth (CAGR)** Revenue · EPS · FCF · Dividend — at 3y, 4y, 5y windows

**Balance sheet** Cash & ST investments · Total debt · Net cash/debt · Goodwill & intangibles · Tangible book/share · D/E · Net debt/EBITDA · Interest coverage · Current/quick ratios

**Capital allocation** Capex · Capex/revenue · SBC · Dividends · Buybacks · Total returned · Shareholder yield

## The Li Lu / Buffett / Munger lens

Beyond the standard ratios, each tear sheet shows a **Business Quality**
panel:

- **Moat score** — composite of gross-margin durability, EBIT-margin
  durability, and ROIC durability (level + stability).
- **Capital allocation grade** — share dilution, payout of FCF,
  buyback discipline.
- **Resilience** — count of down years, max drawdown in EPS & FCF over a cycle.
- **10-year trends** — ROIC, gross margin, FCF margin, free cash flow,
  owner earnings, reinvestment rate, diluted shares outstanding.
- **Valuation football field** — implied value per share from a two-stage
  DCF (bear / base / bull), the company's own 10-year P/E, P/FCF and EV/EBIT
  ranges (25th–75th percentile) applied to TTM numbers, and the 52-week range,
  with today's price as a vertical line.  Also at `GET /api/stock/{ticker}/valuation`.
- **Reverse DCF** — the 10-year FCF growth rate today's price implies, shown
  next to the company's actual 5-year FCF and revenue CAGR.
- **Data-quality panel** — sanity checks on the SEC-derived numbers (currency
  mismatch, assets = liabilities + equity, income-statement nesting, TTM vs
  last FY, missing years, share-count mismatch, stale filing, price vs 52-week
  range).  Any failed check hides the football field, because the multiples
  would be wrong.  (Interactive DCF sliders are not built yet.)

## Screener

Seven built-in strategies — click one from the home page:

- **Li Lu — Long-term Compounder** · durable high-ROIC compounders
- **Buffett — Wonderful Company, Fair Price** · high ROE, sensible multiples
- **Munger — Quality First** · ROIC and margin durability obsession
- **Greenblatt — Magic Formula** · earnings yield × return on capital
- **Lynch — GARP** · P/E ≤ growth rate
- **Graham / Schloss — Deep Value** · cheap on FCF and EV basis
- **Dividend Growth** · FCF-covered dividends with capital discipline

Every strategy is a ~30-line module in `backend/app/strategies/`.  To add
another, create `your_strategy.py`, declare your `Filter`s and an optional
`score(row)` function, and register it — it shows up on the home page and
in `/screener` automatically.

The screener universe lives in `backend/data/universe.txt`.  Edit it to
change the pool.

### Group screen

Pre-computed screens for the **Screens** tab come from **Group screen** — a
saved list of `(strategy, market)` pairs in
`backend/data/cache/scheduled_screen_groups.json`. Runs only when you trigger it
(UI, HTTP, or CLI below).

**HTTP (no UI)** — backend must be running (default port **8001**):

```bash
# See what will run
curl -s http://127.0.0.1:8001/api/screen-jobs/groups | jq .

# Start the full group in the background (same as "Run Group screen")
curl -s -X POST http://127.0.0.1:8001/api/screen-jobs/groups/group_screen/run | jq .
```

`group_id` may also be `core` (legacy alias). Response includes `status: "started"`,
`pair_count`, and `pairs`. Screeners run in-process on the API server; results land in
the DB and show on **Screens** when each finishes. No auth on this route today.

**CLI (foreground, blocks until done)** — from `backend/`:

```bash
python -m app.jobs.cli                    # entire group
python -m app.jobs.cli net_net sec        # one strategy + market
```

## Watchlist

Star any ticker from the tear sheet to add it to your watchlist.  The
watchlist shows a compact comparison grid with the key ratios side by
side.  Stored in `localStorage` and synced to the backend
(`backend/data/watchlist.json`).

## Data caveats

- US-listed filers only (SEC EDGAR limitation).  International ADRs with
  SEC filings work.
- Split adjustments: share counts are back-adjusted when a clean split
  ratio (2×, 4×, 10×, etc.) is detected between consecutive periods.
  EPS and DPS are derived downstream from dollars / adjusted shares.
- Free Finnhub tier is rate-limited (~60 req/min) and lacks some
  enterprise features.  The app works fine without it.
- Currency: there is no FX conversion yet.  Foreign filers (20-F, e.g. TSM
  in TWD) and OTC listings (e.g. NSRGY in CHF) mix statement currency with a
  USD price; the data-quality panel flags these as failed.
- Valuation outputs are heuristics and explicitly not advice.

## Deployment

Structured to deploy later:

- Backend has no mutable state beyond the disk cache and watchlist JSON.
  Put it behind any reverse proxy; swap `cache_dir` and `data/watchlist.json`
  for a DB if you need multi-user.
- Frontend builds statically for everything except `/stock/[ticker]`
  which is server-rendered per request (data comes from the backend).
- `CORS_ORIGINS` env var on the backend controls allowed origins.
- `NEXT_PUBLIC_API_BASE` on the frontend points to the backend.

## Not investment advice

Everything here is for research and learning.  Do your own work.
