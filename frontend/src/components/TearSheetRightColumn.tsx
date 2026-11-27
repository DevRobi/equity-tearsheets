"use client";

import { cn } from "@/lib/cn";
import {
  fmtMoney,
  fmtMoneyFull,
  fmtMultiple,
  fmtPercent,
  fmtShares,
} from "@/lib/format";

type Row = { l: string; v: string };

function isEmptyCell(s: string) {
  return s === "—" || s === "-" || s.trim() === "";
}

function SubCluster({ title, rows }: { title: string; rows: Row[] }) {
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
            <dt className="min-w-0 shrink text-[var(--text-dim)]">{r.l}</dt>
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

export function TearSheetRightColumn({ data }: { data: any }) {
  const m = data.metrics;
  const v = m.valuation;
  const bs = m.balance_sheet;

  const shares = v.shares_outstanding as number | null | undefined;

  const tangibleBookTotal =
    bs.total_equity != null && bs.goodwill_and_intangibles != null
      ? bs.total_equity - bs.goodwill_and_intangibles
      : null;

  const ncavPerShare =
    bs.net_current_asset_value != null && shares
      ? bs.net_current_asset_value / shares
      : null;

  const ttmEbitda = m.ttm?.ebitda as number | null | undefined;
  const debtEbitda =
    ttmEbitda != null &&
    bs.total_debt != null &&
    ttmEbitda > 0 &&
    bs.total_debt >= 0
      ? bs.total_debt / ttmEbitda
      : null;

  const liabilitiesToAssets =
    bs.total_liabilities != null &&
    bs.total_assets != null &&
    bs.total_assets > 0
      ? bs.total_liabilities / bs.total_assets
      : null;
  const cashToTotalLiabilities =
    bs.cash_and_st_invest != null &&
    bs.total_liabilities != null &&
    bs.total_liabilities > 0
      ? bs.cash_and_st_invest / bs.total_liabilities
      : null;
  const cashToCurrentLiabilities =
    bs.cash_and_st_invest != null &&
    bs.current_liabilities != null &&
    bs.current_liabilities > 0
      ? bs.cash_and_st_invest / bs.current_liabilities
      : null;

  const netDebtEbitdaStr =
    bs.net_debt_to_ebitda != null
      ? fmtMultiple(bs.net_debt_to_ebitda, 2)
      : "—";
  const ttmFcf = m.ttm?.fcf as number | null | undefined;
  const netDebtFcf =
    bs.net_cash != null && ttmFcf != null && ttmFcf > 0
      ? -bs.net_cash / ttmFcf
      : null;
  const currentLiabilitiesFcf =
    bs.current_liabilities != null && ttmFcf != null && ttmFcf > 0
      ? bs.current_liabilities / ttmFcf
      : null;
  const totalLiabilitiesFcf =
    bs.total_liabilities != null && ttmFcf != null && ttmFcf > 0
      ? bs.total_liabilities / ttmFcf
      : null;

  const balanceSheetRows: Row[] = [
    { l: "Cash & ST Invest.", v: fmtMoney(bs.cash_and_st_invest) },
    { l: "Total Debt", v: fmtMoney(bs.total_debt) },
    { l: "Net Cash / (Debt)", v: fmtMoney(bs.net_cash) },
    { l: "Total Assets", v: fmtMoney(bs.total_assets) },
    { l: "Total Liabilities", v: fmtMoney(bs.total_liabilities) },
    { l: "Total Equity", v: fmtMoney(bs.total_equity) },
    { l: "Goodwill & Intang.", v: fmtMoney(bs.goodwill_and_intangibles) },
    { l: "Tangible Book Value", v: fmtMoney(tangibleBookTotal) },
    { l: "NCAV (Graham)", v: fmtMoney(bs.net_current_asset_value) },
    {
      l: "Tangible Book/sh",
      v: bs.tangible_book_per_share != null ? fmtMoneyFull(bs.tangible_book_per_share) : "—",
    },
    { l: "NCAV/sh", v: ncavPerShare != null ? fmtMoneyFull(ncavPerShare) : "—" },
  ];

  const leverageRows: Row[] = [
    { l: "D/E Ratio", v: fmtMultiple(bs.debt_to_equity, 2) },
    { l: "Net Debt / EBITDA", v: netDebtEbitdaStr },
    { l: "Net Debt / FCF", v: fmtMultiple(netDebtFcf, 2) },
    { l: "Current Liabilities / FCF", v: fmtMultiple(currentLiabilitiesFcf, 2) },
    { l: "Total Liabilities / FCF", v: fmtMultiple(totalLiabilitiesFcf, 2) },
    { l: "Debt / EBITDA", v: fmtMultiple(debtEbitda, 2) },
    { l: "Interest Coverage", v: fmtMultiple(bs.interest_coverage, 2) },
    { l: "Current Ratio", v: fmtMultiple(bs.current_ratio, 2) },
    { l: "Quick Ratio", v: fmtMultiple(bs.quick_ratio, 2) },
    { l: "Cash / Total Liabilities", v: fmtMultiple(cashToTotalLiabilities, 2) },
    { l: "Cash / Current Liabilities", v: fmtMultiple(cashToCurrentLiabilities, 2) },
    { l: "Liabilities / Assets", v: fmtMultiple(liabilitiesToAssets, 2) },
  ];

  const cashConversionRows: Row[] = [
    { l: "FCF / Net Income", v: fmtPercent(m.quality.fcf_to_ni) },
    { l: "SBC / Net Income", v: fmtPercent(m.quality.sbc_to_ni) },
    { l: "SBC / Revenue", v: fmtPercent(m.quality.sbc_to_revenue) },
    { l: "Capex / D&A", v: fmtMultiple(m.quality.capex_to_da, 2) },
  ];

  const c = data.company;
  const ownershipRows: Row[] = [
    { l: "Float", v: c.float_pct != null ? fmtPercent(c.float_pct) : "—" },
    { l: "Shares Out.", v: fmtShares(v.shares_outstanding) },
    { l: "Insiders %", v: c.insiders_pct != null ? fmtPercent(c.insiders_pct) : "—" },
    { l: "Institutions %", v: c.institutions_pct != null ? fmtPercent(c.institutions_pct) : "—" },
    {
      l: "Institutions (of float)",
      v: c.institutions_float_pct != null ? fmtPercent(c.institutions_float_pct) : "—",
    },
    {
      l: "Institution holders",
      v:
        c.institution_holders != null
          ? String(c.institution_holders.toLocaleString("en-US"))
          : "—",
    },
    {
      l: "Insider net buy 6M",
      v: c.insider_net_buy_6m != null ? fmtPercent(c.insider_net_buy_6m) : "—",
    },
  ];

  return (
    <div
      className="grid h-full min-h-0 content-between gap-2.5"
      role="region"
      aria-label="Fundamentals and multiples"
    >
      <SubCluster title="Balance Sheet" rows={balanceSheetRows} />
      <SubCluster title="Leverage" rows={leverageRows} />
      <SubCluster title="Cash Conversion" rows={cashConversionRows} />
      <SubCluster title="Ownership" rows={ownershipRows} />
    </div>
  );
}
