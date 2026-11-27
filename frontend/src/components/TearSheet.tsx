"use client";

import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import type { ReactNode } from "react";
import { PortfolioButton } from "./PortfolioButton";
import { WatchlistButton } from "./WatchlistButton";
import { PriceChart } from "./PriceChart";
import { GrowthCagrTables } from "./GrowthCagrTables";
import { DividendsPanel } from "./DividendsPanel";
import { TearSheetRightColumn } from "./TearSheetRightColumn";
import { FinancialStatements } from "./FinancialStatements";
import { HistoricalRatiosPanel } from "./HistoricalRatiosPanel";
import { FootballField } from "./FootballField";
import { withBase } from "@/lib/demo";
import { DataQualityBadge, DataQualityPanel } from "./DataQualityPanel";
import {
  fmtMoney,
  fmtMoneyFull,
  fmtMultiple,
  fmtPercent,
  fmtShares,
  fmtYoY,
} from "@/lib/format";
import { cn } from "@/lib/cn";
import { usePortfolio } from "@/lib/portfolio";
type Row = { l: string; v: string };
type AnnualShareRow = {
  end?: string | null;
  fy?: number | null;
  shares_diluted?: number | null;
};

export function TearSheet({
  data,
  showExternalLink = true,
  toolbarControls,
}: {
  data: any;
  showExternalLink?: boolean;
  toolbarControls?: ReactNode;
}) {
  const c = data.company;
  const q = data.quote;
  const m = data.metrics;
  const v = m.valuation;
  const bs = m.balance_sheet;
  const ttm = m.ttm ?? {};

  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  // Tag assigned to this ticker in the portfolio, shown in place of the
  // template classification label once the persisted store has hydrated.
  const portfolioTag = usePortfolio(
    (s) => s.positions.find((p) => p.ticker === c.ticker)?.tag ?? null,
  );

  const margins: Row[] = [
    { l: "Gross Margin", v: fmtPercent(m.margins.gross) },
    { l: "EBITDA Margin", v: fmtPercent(m.margins.ebitda) },
    { l: "EBIT Margin", v: fmtPercent(m.margins.ebit) },
    { l: "Net Margin", v: fmtPercent(m.margins.net) },
    { l: "FCF Margin", v: fmtPercent(m.margins.fcf) },
  ];

  const returns: Row[] = [
    { l: "ROIC", v: fmtPercent(m.returns.roic) },
    { l: "ROCE", v: fmtPercent(m.returns.roce) },
    { l: "ROE", v: fmtPercent(m.returns.roe) },
    { l: "ROA", v: fmtPercent(m.returns.roa) },
    { l: "Asset Turnover", v: fmtMultiple(m.returns.asset_turnover, 2) },
  ];

  const sectorIndustry = [c.sector, c.industry].filter(Boolean).join(" · ");
  const marketCapToEbit =
    v.market_cap != null && ttm.operating_income != null && ttm.operating_income !== 0
      ? v.market_cap / ttm.operating_income
      : null;
  const priceToTangibleBook =
    q.price != null &&
    bs.tangible_book_per_share != null &&
    bs.tangible_book_per_share !== 0
      ? q.price / bs.tangible_book_per_share
      : null;
  const shareHistory = ((m.annual ?? []) as AnnualShareRow[])
    .filter((row) => row.shares_diluted != null && row.shares_diluted > 0)
    .sort((a, b) => String(a.end ?? "").localeCompare(String(b.end ?? "")))
    .slice(-5);
  const oldestShares = shareHistory[0]?.shares_diluted;
  const newestShares = shareHistory[shareHistory.length - 1]?.shares_diluted;
  const sharesChange5y =
    shareHistory.length >= 2 && oldestShares != null && newestShares != null && oldestShares !== 0
      ? newestShares / oldestShares - 1
      : null;
  const cashToCurrentLiabilities =
    bs.cash_and_st_invest != null &&
    bs.current_liabilities != null &&
    bs.current_liabilities > 0
      ? bs.cash_and_st_invest / bs.current_liabilities
      : null;
  const cashToTotalLiabilities =
    bs.cash_and_st_invest != null &&
    bs.total_liabilities != null &&
    bs.total_liabilities > 0
      ? bs.cash_and_st_invest / bs.total_liabilities
      : null;
  const currentLiabilitiesFcf =
    bs.current_liabilities != null && ttm.fcf != null && ttm.fcf > 0
      ? bs.current_liabilities / ttm.fcf
      : null;
  const totalLiabilitiesFcf =
    bs.total_liabilities != null && ttm.fcf != null && ttm.fcf > 0
      ? bs.total_liabilities / ttm.fcf
      : null;
  const annualBuybacks = (m.annual || []) as Array<{
    fy: number;
    buybacks?: number | null;
  }>;
  const buybackYears = [...annualBuybacks]
    .filter((row) => row.fy != null)
    .sort((a, b) => b.fy - a.fy);
  const buybackRows: Row[] = [];
  for (let i = 0; i < Math.min(4, buybackYears.length); i++) {
    const row = buybackYears[i];
    const previous = buybackYears[i + 1];
    const change =
      row.buybacks != null && previous?.buybacks != null && previous.buybacks !== 0
        ? (row.buybacks - previous.buybacks) / Math.abs(previous.buybacks)
        : null;
    buybackRows.push({
      l: `FY ${row.fy}`,
      v: `${fmtMoney(row.buybacks)}\n${change == null ? "—" : fmtPercent(change)}`,
    });
  }
  if (buybackRows.length === 0) buybackRows.push({ l: "—", v: "—" });

  return (
    <section className="relative animate-rise" data-sheet-export-root={c?.ticker || ""}>
      <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev)]">
        <div className="grid items-center gap-2 border-b border-[var(--border)] px-2.5 py-1.5 sm:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
          <div className="mono text-[10px] uppercase tracking-[0.14em] text-[var(--text-fade)] sm:col-start-1 sm:row-start-1">
            {mounted && portfolioTag ? (
              <>Tag · <span className="text-brand-200">{portfolioTag}</span></>
            ) : (
              <>Key Metrics</>
            )}
          </div>
          {toolbarControls ? (
            <div className="justify-self-center sm:col-start-2 sm:row-start-1">
              {toolbarControls}
            </div>
          ) : null}
          <div className="mono hidden text-right text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)] sm:col-start-3 sm:row-start-1 sm:block">
            Valuation · Market · Yield
          </div>
        </div>

        <div className="space-y-1 p-2">
          <div className="grid grid-cols-2 gap-1 sm:grid-cols-4 lg:grid-cols-[repeat(13,minmax(0,1fr))]">
            <Metric compact label="Price">{fmtMoneyFull(q.price)}</Metric>
            <Metric compact label="Mkt Cap">{fmtMoney(v.market_cap)}</Metric>
            <Metric compact label="Revenue">{fmtMoney(ttm.revenue)}</Metric>
            <Metric compact label="Net Income">{fmtMoney(ttm.net_income)}</Metric>
            <Metric compact label="FCF">{fmtMoney(ttm.fcf)}</Metric>
            <Metric compact label="P/E">{fmtMultiple(v.pe_ttm)}</Metric>
            <Metric compact label="PEG">{fmtMultiple(v.peg, 2)}</Metric>
            <Metric compact label="P/FCF">{fmtMultiple(v.p_fcf)}</Metric>
            <Metric compact label="P/B">{fmtMultiple(v.p_book)}</Metric>
            <Metric compact label="P/S">{fmtMultiple(v.p_sales)}</Metric>
            <Metric compact label="P/TBV">
              {fmtMultiple(priceToTangibleBook)}
            </Metric>
            <Metric compact label="MCAP / EBIT">{fmtMultiple(marketCapToEbit)}</Metric>
            <Metric compact label="Net Cash">
              {v.net_cash == null ? (
                <span className="text-[var(--text-fade)]">—</span>
              ) : (
                <span className={v.net_cash >= 0 ? "text-emerald-300" : "text-red-300"}>
                  {fmtMoney(v.net_cash)}
                </span>
              )}
            </Metric>
          </div>
          <div className="grid grid-cols-2 gap-1 sm:grid-cols-4 lg:grid-cols-[repeat(13,minmax(0,1fr))]">
            <Metric compact dense label="EV">{fmtMoney(v.enterprise_value)}</Metric>
            <Metric compact dense label="EV/EBITDA">{fmtMultiple(v.ev_ebitda)}</Metric>
            <Metric compact dense label="Div Yield">{fmtPercent(v.dividend_yield)}</Metric>
            <Metric compact dense label="NCAV / MCap">{fmtMultiple(bs.ncav_to_market_cap, 2)}</Metric>
            <Metric compact dense label="Shares Change 5Y">
              <SignedPercent value={sharesChange5y} />
            </Metric>
            <Metric compact dense label="Net Debt">
              {v.net_cash == null ? (
                <span className="text-[var(--text-fade)]">—</span>
              ) : (
                <span className={v.net_cash <= 0 ? "text-red-300" : "text-emerald-300"}>
                  {fmtMoney(-v.net_cash)}
                </span>
              )}
            </Metric>
            <Metric compact dense label="Revenue CAGR 3Y">{fmtYoY(m.growth.revenue_3y)}</Metric>
            <Metric compact dense label="EPS CAGR 3Y">{fmtYoY(m.growth.eps_3y)}</Metric>
            <Metric compact dense label="FCF CAGR 3Y">{fmtYoY(m.growth.fcf_3y)}</Metric>
            <Metric compact dense label="Cash / Current Liab.">
              {fmtMultiple(cashToCurrentLiabilities, 2)}
            </Metric>
            <Metric compact dense label="Cash / Total Liab.">
              {fmtMultiple(cashToTotalLiabilities, 2)}
            </Metric>
            <Metric compact dense label="Current Liab. / FCF">
              {fmtMultiple(currentLiabilitiesFcf, 2)}
            </Metric>
            <Metric compact dense label="Total Liab. / FCF">
              {fmtMultiple(totalLiabilitiesFcf, 2)}
            </Metric>
          </div>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-[minmax(245px,0.68fr)_minmax(0,1.46fr)_minmax(245px,0.68fr)] lg:items-stretch">
        <div
          className="grid h-full min-h-0 content-between gap-2.5"
          role="region"
          aria-label="Margins, growth, buybacks, and dividends"
        >
          <Cluster title="Margins (TTM)" rows={margins} />
          <Cluster title="Returns on Capital" rows={returns} />
          <SharesHistory rows={shareHistory} change={sharesChange5y} />
          <GrowthCagrTables
            growth={m.growth as Record<string, unknown>}
            variant="tearSheet"
          />
          <Cluster title="Buyback History" rows={buybackRows} />
          <DividendsPanel data={data} />
        </div>

        <div className="relative flex h-full min-h-0 flex-col gap-3 rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] p-3">
          <div className="flex w-full items-start justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
              {c.logo ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={c.logo}
                  alt=""
                  className="h-8 w-8 shrink-0 rounded-md border border-[var(--border)] bg-white/95 object-contain p-1 sm:h-9 sm:w-9"
                />
              ) : (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[var(--border-strong)] bg-white text-[10px] font-bold text-black sm:h-9 sm:w-9 sm:text-[11px]">
                  {c.ticker.slice(0, 4)}
                </div>
              )}
              <div className="min-w-0">
                <div className="mono text-[10px] uppercase tracking-[0.16em] text-[var(--text-fade)] sm:text-[11px] sm:tracking-[0.18em]">
                  {c.ticker}
                </div>
                <div className="truncate text-[11px] text-white sm:text-[12px]">{c.name}</div>
                {sectorIndustry ? (
                  <div className="mt-0.5 truncate text-[9px] text-[var(--text-dim)] sm:text-[10px]">
                    {sectorIndustry}
                  </div>
                ) : null}
                {c.exchange ? (
                  <div className="mono mt-0.5 text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)] sm:text-[10px] sm:tracking-[0.14em]">
                    {c.exchange}
                  </div>
                ) : null}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <DataQualityBadge dq={data.data_quality} />
              <PortfolioButton ticker={c.ticker} price={q.price} />
              <WatchlistButton ticker={c.ticker} price={q.price} />
              {showExternalLink ? (
                <a
                  href={withBase(`/stock/${c.ticker}`)}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Open equity sheet in a new tab"
                  aria-label="Open equity sheet in a new tab"
                  className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)] px-2 py-1 text-[11px] text-[var(--text-dim)] transition-colors hover:border-[var(--border-strong)] hover:text-white"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">New tab</span>
                </a>
              ) : null}
            </div>
          </div>

          <div className="min-h-[200px] flex-shrink-0 sm:min-h-[240px] lg:min-h-[280px]">
            <PriceChart ticker={c.ticker} variant="embedded" />
          </div>

          <div className="min-w-0 flex-1 overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-elev)]">
            <FinancialStatements
              variant="embedded"
              annual={m.annual ?? []}
              quarterly={m.quarterly ?? []}
              annualYears={data.data_source === "yfinance_intl" ? 3 : 5}
            />
          </div>

        </div>

        <div className="h-full min-h-0">
          <TearSheetRightColumn data={data} />
        </div>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-3">
        <div className="min-w-0 lg:col-span-2">
          <FootballField data={data.valuation?.football_field} />
        </div>
        <div className="min-w-0">
          <DataQualityPanel dq={data.data_quality} />
        </div>
      </div>

      <div className="mt-3">
        <HistoricalRatiosPanel ticker={c.ticker} quality={data.quality} annual={m.annual ?? []} />
      </div>
    </section>
  );
}

function SignedPercent({ value }: { value: number | null | undefined }) {
  if (value == null || Number.isNaN(value)) {
    return <span className="text-[var(--text-fade)]">—</span>;
  }
  return (
    <span className={value >= 0 ? "text-emerald-300" : "text-red-300"}>
      {value >= 0 ? "+" : ""}
      {(value * 100).toFixed(1)}%
    </span>
  );
}

function SharesHistory({
  rows,
  change,
}: {
  rows: AnnualShareRow[];
  change: number | null;
}) {
  return (
    <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-elev)]">
      <div className="mono border-b border-[var(--border)] px-2.5 py-1.5 text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)]">
        Shares Outstanding
      </div>
      <div className="grid grid-cols-3 divide-x divide-[var(--border-faint)] sm:grid-cols-6">
        {rows.map((row) => (
          <div key={`${row.end}-${row.fy}`} className="min-w-0 px-1.5 py-1 text-center">
            <div className="mono text-[7px] uppercase tracking-[0.08em] text-[var(--text-fade)]">
              FY{row.fy ?? String(row.end ?? "").slice(0, 4)}
            </div>
            <div className="mono tnum mt-0.5 truncate text-[9px] text-white">
              {fmtShares(row.shares_diluted)}
            </div>
          </div>
        ))}
        <div className="min-w-0 px-1.5 py-1 text-center">
          <div className="mono text-[7px] uppercase tracking-[0.08em] text-[var(--text-fade)]">
            5Y Change
          </div>
          <div className="mono tnum mt-0.5 truncate text-[9px]">
            <SignedPercent value={change} />
          </div>
        </div>
      </div>
    </div>
  );
}

function isEmptyCell(s: string) {
  return s === "—" || s === "-" || s.trim() === "";
}

function Metric({
  label,
  children,
  className = "",
  compact = false,
  dense = false,
}: {
  label: string;
  children: React.ReactNode;
  className?: string;
  compact?: boolean;
  dense?: boolean;
}) {
  const muted = typeof children === "string" && isEmptyCell(children);
  return (
    <div
      className={cn(
        "rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)]",
        compact
          ? dense
            ? "min-w-0 px-1 py-1"
            : "px-2 py-1 sm:px-2.5 sm:py-1.5"
          : "px-3 py-2",
        className,
      )}
    >
      <div
        className={cn(
          "mono uppercase tracking-[0.12em] text-[var(--text-fade)]",
          compact
            ? dense
              ? "truncate text-[6px] tracking-[0.06em] xl:text-[7px]"
              : "text-[7px] sm:text-[8px]"
            : "text-[9px] tracking-[0.14em]",
        )}
      >
        {label}
      </div>
      <div
        className={cn(
          "mono tnum leading-tight sm:truncate",
          compact
            ? dense
              ? "mt-0.5 min-h-[1rem] truncate text-[8px] xl:text-[9px]"
              : "mt-0.5 min-h-[1rem] text-[9px] sm:text-[10px]"
            : "mt-1 min-h-[1.125rem] text-[12px] leading-snug",
          muted ? "text-[var(--text-fade)]" : "text-white",
        )}
      >
        {children}
      </div>
    </div>
  );
}

function Cluster({ title, rows }: { title: string; rows: Row[] }) {
  return (
    <div className="group overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] transition-colors duration-500 ease-smooth hover:border-[var(--border-strong)] hover:bg-[var(--bg-elev-2)]">
      <div className="mono flex items-center justify-between border-b border-[var(--border)] px-2.5 py-1.5 text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)]">
        <span>{title}</span>
      </div>
      <dl className="divide-y divide-[var(--border-faint)]">
        {rows.map((r) => (
          <div
            key={r.l}
            className="flex items-baseline justify-between gap-2 px-2.5 py-1 text-[10px] leading-tight"
          >
            <dt className="min-w-0 text-[var(--text-dim)]">{r.l}</dt>
            <dd
              className={cn(
                "mono tnum max-w-[52%] shrink-0 text-right text-[10px] tabular-nums leading-tight",
                isEmptyCell(r.v) ? "text-[var(--text-fade)]" : "text-white",
              )}
            >
              <span className="whitespace-pre-line">{r.v}</span>
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
