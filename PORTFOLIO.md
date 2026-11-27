# Equity Tear Sheets: portfolio notes

**Pitch:** A self-hosted Value Line-style tear sheet. It builds fundamentals from SEC XBRL filings, values the company several ways, and flags numbers that look wrong before I rely on them.

## What it does
- **Tear sheet** for any SEC filer: about 40 ratios, 10-year trends, a moat score and as-filed statements.
- **Valuation football field.** Shows implied value per share from a bear/base/bull two-stage DCF, plus the company's own 10-year P/E, P/FCF and EV/EBIT ranges applied to TTM figures, plus the 52-week range. The current price is drawn as a line. A reverse DCF shows the growth rate the price implies.
- **Data-quality panel.** Runs 11 sanity checks (currency mismatch, assets = liabilities + equity, TTM vs last FY, missing years, share-count mismatch, stale filing, …). If any check fails, the football field is hidden.
- **Superinvestor best ideas** (`/best-ideas`): the latest 13F filings of 11 managers, pooled and ranked by % of each portfolio, plus NEW and ADD positions versus the prior quarter. Options are excluded from weights, share classes merged by CUSIP issuer, tickers mapped through OpenFIGI.
- **Screeners** for investor styles over a local SQLite database of about 10k SEC names plus foreign markets, kept fresh by a cron ingester.

## How I use it
1. I run a screener, for example Li Lu compounders or Greenblatt.
2. I open the tear sheet and look at the data-quality badge first. If it's red, I go to the 10-K instead.
3. On the football field I check where the price sits against the company's own history, and whether the reverse-DCF growth is believable next to its actual FCF CAGR.
4. Then I read the filing. The tool narrows the search; it doesn't decide.

## Architecture
```
SEC EDGAR (XBRL, EdgarTools) ─┐                         ┌─ Next.js 14 tear sheet / screener
Finnhub + yfinance (prices) ──┼─> FastAPI ─> SQLite ────┤
financialdata.net (symbols) ──┘   metrics/ analysis/    └─ /api/stock/{t}/valuation (JSON)
           cron ingester ──────> fundamentals_rows, tearsheet_cache
```
Checks and football field are pure functions over the cached payload, run on every request.

## Run it
```bash
make install
cp backend/.env.example backend/.env   # set SEC_USER_AGENT
make test                         # 58 backend unit tests
make dev                          # API :8001, UI :3000
make dev BACKEND_PORT=8100 FRONTEND_PORT=3100   # other ports
```

## Best screenshots
- `/stock/COST`: tear sheet, football field, green data-quality panel.
- `/stock/AAPL`: price above every DCF scenario; reverse DCF implies ~16% growth vs ~8% historical FCF growth.
- `/stock/TSM`: "Don't trust": TWD statements, USD price, so the chart is hidden.
- `/screener`, and `http://localhost:8001/docs` for the API.

## Stack
Python 3.13, FastAPI, SQLAlchemy/SQLite, EdgarTools, pandas, yfinance, pytest · Next.js 14, TypeScript, Tailwind, Recharts.
