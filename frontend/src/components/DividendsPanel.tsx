import { StatsCard } from "./StatsCard";
import { fmtDate, fmtMoneyFull, fmtPercent } from "@/lib/format";

function hasDividend(dv: any): boolean {
  if (!dv) return false;
  const dps = dv.annual_dps;
  const y = dv.yield_;
  const p = dv.payout_ratio;
  return (
    (typeof dps === "number" && dps > 0) ||
    (typeof y === "number" && y > 0) ||
    (typeof p === "number" && p > 0)
  );
}

/** Compact dividends block — sits to the right of financial statements on the equity sheet. */
export function DividendsPanel({ data }: { data: any }) {
  const dv = data.metrics.dividends;
  const c = data.company;

  if (hasDividend(dv)) {
    return (
      <StatsCard
        dense
        className="flex h-full min-h-0 flex-col"
        title="Dividends"
        rows={[
          {
            label: "TTM DPS",
            value: dv.annual_dps != null ? fmtMoneyFull(dv.annual_dps, 2) : "—",
          },
          { label: "Yield", value: fmtPercent(dv.yield_) },
          { label: "Payout Ratio", value: fmtPercent(dv.payout_ratio) },
          {
            label: "Ex-div Date",
            value: c.ex_dividend_date ? fmtDate(c.ex_dividend_date) : "—",
          },
        ]}
      />
    );
  }

  return (
    <div className="card flex h-full min-h-0 flex-col">
      <div className="mono flex items-center justify-between border-b border-[var(--border)] px-3.5 py-2 text-[10px] uppercase tracking-[0.16em] text-[var(--text-dim)]">
        <span>Dividends</span>
      </div>
      <div className="flex flex-1 flex-col items-start justify-center gap-1 px-3.5 py-4 text-[12px]">
        <span className="text-white">No dividend paid</span>
        <span className="text-[var(--text-fade)]">
          {c.ticker} has not declared a regular cash dividend.
        </span>
      </div>
    </div>
  );
}
