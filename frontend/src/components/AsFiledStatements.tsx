"use client";

import { useMemo, useState } from "react";
import { ExternalLink, FileText } from "lucide-react";
import type { AsFiled, RenderedLine } from "@/lib/api";
import { cn } from "@/lib/cn";

const STATEMENT_ORDER: { key: string; label: string }[] = [
  { key: "income", label: "Income Statement" },
  { key: "balance_sheet", label: "Balance Sheet" },
  { key: "cash_flow", label: "Cash Flow" },
  { key: "comprehensive", label: "Comprehensive Income" },
  { key: "equity", label: "Shareholders' Equity" },
];

/**
 * Displays the SEC-rendered statements from the filing archive.
 *
 * This view is deliberately unopinionated: labels, ordering, indentation,
 * and period headers all come straight from the filer's XBRL presentation
 * linkbase (via SEC's pre-rendered R*.htm).  Our concept mapping plays no
 * role here, so there's nothing to "get wrong".
 */
export function AsFiledStatements({ data }: { data: AsFiled }) {
  const availableKeys = useMemo(
    () => STATEMENT_ORDER.filter((s) => data.statements[s.key]).map((s) => s.key),
    [data.statements],
  );
  const [active, setActive] = useState<string>(availableKeys[0] || "income");
  const stmt = data.statements[active];

  if (!stmt) return null;

  const unitScale = detectScale(stmt.unit_hint || "");

  return (
    <div className="card">
      <div className="card-head flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <FileText className="h-3.5 w-3.5" />
          <span>Statements as Filed</span>
          <span className="ml-2 normal-case text-[10px] text-[var(--text-fade)]">
            {data.filing.form} · filed {formatDate(data.filing.filing_date)}
          </span>
        </div>
        <a
          href={`${data.filing.archive_url}/${data.filing.primary_doc}`}
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-1 text-[10px] uppercase tracking-widest text-brand-300 hover:underline"
        >
          View on SEC.gov
          <ExternalLink className="h-3 w-3" />
        </a>
      </div>

      <div className="flex gap-1 border-b border-[var(--border)] px-4 pt-3">
        {availableKeys.map((k) => {
          const s = STATEMENT_ORDER.find((x) => x.key === k)!;
          return (
            <button
              key={k}
              onClick={() => setActive(k)}
              className={cn(
                "rounded-t-md border-b-2 px-3 py-1.5 text-xs uppercase tracking-widest transition-colors",
                active === k
                  ? "border-brand-500 text-white"
                  : "border-transparent text-[var(--text-dim)] hover:text-white",
              )}
            >
              {s.label}
            </button>
          );
        })}
      </div>

      <div className="px-4 py-3 text-[10px] uppercase tracking-widest text-[var(--text-fade)]">
        {stmt.title}
        {stmt.periods_label && <> · {stmt.periods_label}</>}
        {stmt.unit_hint && <> · {stmt.unit_hint}</>}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] text-[var(--text-dim)]">
              <th className="sticky left-0 bg-[var(--bg-elev)] px-4 py-2 text-left font-medium">
                Line item
              </th>
              {stmt.periods.map((p) => (
                <th key={p} className="px-4 py-2 text-right font-medium">
                  {p}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {stmt.lines.map((line, i) => (
              <StatementRow key={i} line={line} scale={unitScale} />
            ))}
          </tbody>
        </table>
      </div>

      <div className="border-t border-[var(--border)] px-4 py-2 text-[10px] uppercase tracking-widest text-[var(--text-fade)]">
        Rendered from {data.filing.accession} · Filer&apos;s own line items + us-gaap tags
      </div>
    </div>
  );
}

// Per-share rows (EPS, dividends/book value per share) are reported in absolute
// dollars-per-share even when the statement is "in thousands" — never scale them.
function isPerShareLine(line: RenderedLine): boolean {
  const concept = (line.concept || "").toLowerCase();
  if (concept.includes("pershare")) return true;
  return /\bper\s+(?:basic\s+|diluted\s+|common\s+)?share\b/.test((line.label || "").toLowerCase());
}

function StatementRow({ line, scale }: { line: RenderedLine; scale: number }) {
  const isHeader = line.is_abstract;
  const isTotal = line.is_total;
  const effScale = isPerShareLine(line) ? 1 : scale;
  return (
    <tr className="border-b border-[var(--border)]">
      <td
        className={cn(
          "sticky left-0 bg-[var(--bg-elev)] px-4 py-2",
          isHeader && "font-semibold text-[var(--text-dim)]",
          isTotal && "font-semibold",
        )}
      >
        <span>{line.label}</span>
      </td>
      {line.values.map((v, i) => (
        <td
          key={i}
          className={cn(
            "tnum px-4 py-2 text-right",
            isTotal && "font-semibold",
            isTotal && "border-t border-[var(--border)]",
            v != null && v < 0 && "text-[var(--text-dim)]",
          )}
        >
          {v == null ? "" : formatScaled(v, effScale)}
        </td>
      ))}
    </tr>
  );
}

/**
 * NVDA's income statement unit hint is "USD ($) shares in Millions, $ in
 * Millions". Most filers scale to millions; some to thousands. We look
 * for that keyword to decide how to expand raw values for display.
 */
function detectScale(hint: string): number {
  const h = hint.toLowerCase();
  if (h.includes("in millions")) return 1e6;
  if (h.includes("in thousands")) return 1e3;
  if (h.includes("in billions")) return 1e9;
  return 1;
}

function formatScaled(v: number, scale: number): string {
  const scaled = v * scale;
  const abs = Math.abs(scaled);
  let display: string;
  if (scale === 1) {
    display = scaled.toLocaleString("en-US", { maximumFractionDigits: 2 });
  } else if (abs >= 1e9) {
    display = (scaled / 1e9).toFixed(2) + "B";
  } else if (abs >= 1e6) {
    display = (scaled / 1e6).toFixed(0) + "M";
  } else if (abs >= 1e3) {
    display = (scaled / 1e3).toFixed(0) + "K";
  } else {
    display = scaled.toFixed(0);
  }
  if (scaled < 0 && !display.startsWith("-")) display = `(${display.replace("-", "")})`;
  return display;
}

function formatDate(d: string): string {
  try {
    return new Date(d).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
  } catch {
    return d;
  }
}
