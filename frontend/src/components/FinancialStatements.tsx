"use client";

import { useMemo, useState } from "react";
import { fmtMoney, fmtPercent, fmtYoY } from "@/lib/format";
import { cn } from "@/lib/cn";

type StmtRow = {
  fy: number;
  end: string;
  fp?: string | null;
  revenue: number | null;
  cost_of_revenue: number | null;
  gross_profit: number | null;
  rnd: number | null;
  sga: number | null;
  operating_income: number | null;
  da: number | null;
  ebitda: number | null;
  net_income: number | null;
  eps_diluted: number | null;
  shares_diluted: number | null;
  assets: number | null;
  equity: number | null;
  cash: number | null;
  short_term_investments?: number | null;
  receivables?: number | null;
  inventory?: number | null;
  current_assets?: number | null;
  ppe?: number | null;
  goodwill?: number | null;
  intangibles?: number | null;
  accounts_payable?: number | null;
  current_liabilities?: number | null;
  short_term_debt: number | null;
  long_term_debt: number | null;
  total_debt?: number | null;
  retained_earnings?: number | null;
  cfo: number | null;
  capex: number | null;
  fcf: number | null;
  sbc: number | null;
  dividends_paid: number | null;
  buybacks: number | null;
};

type Tab = "income" | "balance" | "cashflow";

function colLabel(r: StmtRow, cadence: "annual" | "quarterly"): string {
  if (cadence === "annual") return `FY${r.fy}`;
  const y = String(r.fy).slice(-2);
  if (r.fp) return `${r.fp} '${y}`;
  return r.end.length >= 10 ? `${r.end.slice(5, 7)}/${r.end.slice(2, 4)}` : r.end;
}

export function FinancialStatements({
  annual,
  quarterly = [],
  variant = "standalone",
  annualYears = 5,
}: {
  annual: StmtRow[];
  quarterly?: StmtRow[];
  variant?: "standalone" | "embedded";
  annualYears?: number;
}) {
  const [tab, setTab] = useState<Tab>("income");
  const [cadence, setCadence] = useState<"annual" | "quarterly">("annual");

  const series = cadence === "annual" ? annual : quarterly;
  const n = cadence === "annual" ? annualYears : 8;
  const cols = useMemo(() => series.slice(-n).reverse(), [series, n]);

  const growthLabel = cadence === "annual" ? "YoY Growth" : "QoQ Growth";

  const embedded = variant === "embedded";
  const wrap = embedded ? "" : "card";

  return (
    <div className={cn(wrap, "min-w-0 overflow-hidden")}>
      <div
        className={cn(
          "card-head flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between",
          embedded && "border-b border-[var(--border)] px-3 py-2",
        )}
      >
        <div className="flex flex-wrap items-center gap-1">
          {(["annual", "quarterly"] as const).map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => setCadence(c)}
              className={cn(
                "rounded-md px-2 py-0.5 text-[10px] uppercase tracking-[0.14em]",
                cadence === c
                  ? "bg-[var(--bg-elev-2)] text-white"
                  : "text-[var(--text-dim)] hover:text-white",
              )}
            >
              {c === "annual" ? "Annual" : "Quarterly"}
            </button>
          ))}
          <span className="mx-1 hidden text-[var(--text-fade)] sm:inline">·</span>
          {(
            [
              ["income", "Income"],
              ["balance", "Balance"],
              ["cashflow", "Cash Flow"],
            ] as [Tab, string][]
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={cn(
                "rounded-md px-2 py-0.5 text-[10px] uppercase tracking-[0.14em]",
                tab === id
                  ? "bg-[var(--bg-elev-2)] text-white"
                  : "text-[var(--text-dim)] hover:text-white",
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <span
          className={cn(
            "text-[9px] uppercase tracking-[0.14em] text-[var(--text-fade)]",
            embedded && "sm:text-right",
          )}
        >
          USD · SEC
        </span>
      </div>

      {cols.length === 0 ? (
        <div className="px-3 py-6 text-center text-[12px] text-[var(--text-fade)]">
          {cadence === "quarterly"
            ? "No quarterly filing data in SEC facts for this symbol."
            : "No annual statement history."}
        </div>
      ) : (
        <div className={embedded ? "min-w-0" : "overflow-x-auto"}>
          <table
            className={cn(
              "w-full border-collapse",
              embedded ? "text-[10px]" : "text-sm",
            )}
          >
            <thead>
              <tr className="border-b border-[var(--border)] text-[var(--text-dim)]">
                <th
                  scope="col"
                  className="sticky left-0 bg-[var(--bg-elev)] px-2 py-1.5 text-left font-medium sm:px-3 sm:py-2"
                >
                  USD
                </th>
                {cols.map((c) => (
                  <th
                    key={c.end}
                    scope="col"
                    className="mono whitespace-nowrap px-1.5 py-1.5 text-right font-medium sm:px-3 sm:py-2"
                  >
                    {colLabel(c, cadence)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tab === "income" && (
                <IncomeRows cols={cols} growthLabel={growthLabel} compact={embedded} />
              )}
              {tab === "balance" && <BalanceRows cols={cols} compact={embedded} />}
              {tab === "cashflow" && <CashflowRows cols={cols} compact={embedded} />}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Row({
  label,
  cols,
  accessor,
  kind = "money",
  bold,
  indent,
  compact,
}: {
  label: string;
  cols: StmtRow[];
  accessor: (r: StmtRow) => number | null;
  kind?: "money" | "percent" | "number";
  bold?: boolean;
  indent?: boolean;
  compact?: boolean;
}) {
  const px = compact ? "px-2 py-0.5 sm:px-3 sm:py-1.5" : "px-4 py-2";
  return (
    <tr className="border-b border-[var(--border)]">
      <td
        className={cn(
          `sticky left-0 bg-[var(--bg-elev)] ${px} ${bold ? "font-semibold" : ""}`,
          indent ? "pl-6 text-[var(--text-dim)] sm:pl-8" : "",
        )}
      >
        {label}
      </td>
      {cols.map((c) => {
        const v = accessor(c);
        return (
          <td
            key={c.end}
            className={cn(
              "tnum text-right",
              px,
              bold ? "font-semibold" : "",
            )}
          >
            {kind === "money" ? fmtMoney(v) : kind === "percent" ? fmtPercent(v) : v ?? "—"}
          </td>
        );
      })}
    </tr>
  );
}

function IncomeRows({
  cols,
  growthLabel,
  compact,
}: {
  cols: StmtRow[];
  growthLabel: string;
  compact?: boolean;
}) {
  const yoy = cols.map((c, i) => {
    const next = cols[i + 1];
    if (!next || !next.revenue || !c.revenue) return null;
    return (c.revenue - next.revenue) / next.revenue;
  });
  return (
    <>
      <Row label="Revenue" cols={cols} accessor={(r) => r.revenue} bold compact={compact} />
      <tr className="border-b border-[var(--border)]">
        <td
          className={cn(
            "sticky left-0 bg-[var(--bg-elev)] text-[var(--text-dim)]",
            compact ? "px-2 py-0.5 pl-4 sm:px-3 sm:py-1 sm:pl-6" : "px-4 py-2 pl-8",
          )}
        >
          {growthLabel}
        </td>
        {cols.map((c, i) => (
          <td
            key={c.end}
            className={cn(
              "tnum text-right text-[var(--text-dim)]",
              compact ? "px-2 py-0.5 sm:px-3 sm:py-1" : "px-4 py-2",
            )}
          >
            {fmtYoY(yoy[i])}
          </td>
        ))}
      </tr>
      <Row label="Gross Profit" cols={cols} accessor={(r) => r.gross_profit} compact={compact} />
      <Row
        label="Gross Margin"
        cols={cols}
        accessor={(r) => (r.gross_profit && r.revenue ? r.gross_profit / r.revenue : null)}
        kind="percent"
        indent
        compact={compact}
      />
      <Row label="R&D" cols={cols} accessor={(r) => r.rnd} indent compact={compact} />
      <Row label="SG&A" cols={cols} accessor={(r) => r.sga} indent compact={compact} />
      <Row label="EBIT" cols={cols} accessor={(r) => r.operating_income} bold compact={compact} />
      <Row
        label="EBIT Margin"
        cols={cols}
        accessor={(r) => (r.operating_income && r.revenue ? r.operating_income / r.revenue : null)}
        kind="percent"
        indent
        compact={compact}
      />
      <Row label="D&A" cols={cols} accessor={(r) => r.da} indent compact={compact} />
      <Row label="EBITDA" cols={cols} accessor={(r) => r.ebitda} compact={compact} />
      <Row
        label="EBITDA Margin"
        cols={cols}
        accessor={(r) => (r.ebitda && r.revenue ? r.ebitda / r.revenue : null)}
        kind="percent"
        indent
        compact={compact}
      />
      <Row label="Net Income" cols={cols} accessor={(r) => r.net_income} bold compact={compact} />
      <Row
        label="Net Margin"
        cols={cols}
        accessor={(r) => (r.net_income && r.revenue ? r.net_income / r.revenue : null)}
        kind="percent"
        indent
        compact={compact}
      />
      <tr className="border-b border-[var(--border)]">
        <td className={cn("sticky left-0 bg-[var(--bg-elev)]", compact ? "px-2 py-0.5 sm:px-3 sm:py-1" : "px-4 py-2")}>
          EPS (diluted)
        </td>
        {cols.map((c) => (
          <td
            key={c.end}
            className={cn("tnum text-right", compact ? "px-2 py-0.5 sm:px-3 sm:py-1" : "px-4 py-2")}
          >
            {c.net_income && c.shares_diluted
              ? `$${(c.net_income / c.shares_diluted).toFixed(2)}`
              : c.eps_diluted != null
                ? `$${c.eps_diluted.toFixed(2)}`
                : "—"}
          </td>
        ))}
      </tr>
      <tr className="border-b border-[var(--border)]">
        <td className={cn("sticky left-0 bg-[var(--bg-elev)]", compact ? "px-2 py-0.5 sm:px-3 sm:py-1" : "px-4 py-2")}>
          Shares (dil., M)
        </td>
        {cols.map((c) => (
          <td
            key={c.end}
            className={cn("tnum text-right", compact ? "px-2 py-0.5 sm:px-3 sm:py-1" : "px-4 py-2")}
          >
            {c.shares_diluted ? (c.shares_diluted / 1e6).toFixed(0) : "—"}
          </td>
        ))}
      </tr>
    </>
  );
}

function BalanceRows({ cols, compact }: { cols: StmtRow[]; compact?: boolean }) {
  return (
    <>
      <SectionRow label="Assets" cols={cols} compact={compact} />
      <Row label="Cash & Equivalents" cols={cols} accessor={(r) => r.cash} compact={compact} />
      <Row label="ST Investments" cols={cols} accessor={(r) => r.short_term_investments ?? null} compact={compact} />
      <Row label="Receivables" cols={cols} accessor={(r) => r.receivables ?? null} compact={compact} />
      <Row label="Inventory" cols={cols} accessor={(r) => r.inventory ?? null} compact={compact} />
      <Row label="Total Current Assets" cols={cols} accessor={(r) => r.current_assets ?? null} bold compact={compact} />
      <Row label="PP&E (net)" cols={cols} accessor={(r) => r.ppe ?? null} compact={compact} />
      <Row
        label="Goodwill & Intang."
        cols={cols}
        accessor={(r) => sumPresent(r.goodwill, r.intangibles)}
        compact={compact}
      />
      <Row label="Total Assets" cols={cols} accessor={(r) => r.assets} bold compact={compact} />

      <SectionRow label="Liabilities" cols={cols} compact={compact} />
      <Row label="Accounts Payable" cols={cols} accessor={(r) => r.accounts_payable ?? null} compact={compact} />
      <Row label="Short-term Debt" cols={cols} accessor={(r) => r.short_term_debt} compact={compact} />
      <Row
        label="Total Current Liab."
        cols={cols}
        accessor={(r) => r.current_liabilities ?? null}
        bold
        compact={compact}
      />
      <Row label="Long-term Debt" cols={cols} accessor={(r) => r.long_term_debt} compact={compact} />
      <Row
        label="Total Debt"
        cols={cols}
        accessor={(r) =>
          r.total_debt ?? sumPresent(r.short_term_debt, r.long_term_debt)
        }
        bold
        compact={compact}
      />

      <SectionRow label="Equity" cols={cols} compact={compact} />
      <Row label="Retained Earnings" cols={cols} accessor={(r) => r.retained_earnings ?? null} compact={compact} />
      <Row label="Total Equity" cols={cols} accessor={(r) => r.equity} bold compact={compact} />
      <Row
        label="Net Cash / (Debt)"
        cols={cols}
        accessor={(r) => {
          const liquidity = sumPresent(r.cash, r.short_term_investments);
          const debt = r.total_debt ?? sumPresent(r.short_term_debt, r.long_term_debt);
          return liquidity == null || debt == null ? null : liquidity - debt;
        }}
        bold
        compact={compact}
      />
    </>
  );
}

function SectionRow({
  label,
  cols,
  compact,
}: {
  label: string;
  cols: StmtRow[];
  compact?: boolean;
}) {
  return (
    <tr className="border-y border-[var(--border-strong)] bg-[var(--bg-elev-2)]">
      <th
        colSpan={cols.length + 1}
        className={cn(
          "sticky left-0 text-left font-mono text-[9px] uppercase tracking-[0.16em] text-white",
          compact ? "px-2 py-1 sm:px-3" : "px-4 py-2",
        )}
      >
        {label}
      </th>
    </tr>
  );
}

function sumPresent(...values: Array<number | null | undefined>): number | null {
  const present = values.filter((value): value is number => value != null);
  return present.length > 0 ? present.reduce((sum, value) => sum + value, 0) : null;
}

function CashflowRows({ cols, compact }: { cols: StmtRow[]; compact?: boolean }) {
  return (
    <>
      <Row label="Cash from Operations" cols={cols} accessor={(r) => r.cfo} bold compact={compact} />
      <Row label="Capex" cols={cols} accessor={(r) => (r.capex != null ? -Math.abs(r.capex) : null)} compact={compact} />
      <Row label="Free Cash Flow" cols={cols} accessor={(r) => r.fcf} bold compact={compact} />
      <Row
        label="FCF Margin"
        cols={cols}
        accessor={(r) => (r.fcf != null && r.revenue ? r.fcf / r.revenue : null)}
        kind="percent"
        indent
        compact={compact}
      />
      <Row label="Stock-based Comp" cols={cols} accessor={(r) => r.sbc} indent compact={compact} />
      <Row
        label="Dividends Paid"
        cols={cols}
        accessor={(r) => (r.dividends_paid != null ? -Math.abs(r.dividends_paid) : null)}
        compact={compact}
      />
      <Row
        label="Buybacks"
        cols={cols}
        accessor={(r) => (r.buybacks != null ? -Math.abs(r.buybacks) : null)}
        compact={compact}
      />
    </>
  );
}
