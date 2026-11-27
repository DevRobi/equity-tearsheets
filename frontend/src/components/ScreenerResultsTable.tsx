"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { persistResultNavContext, stockHref } from "@/lib/screenerResultNav";
import { fmtMoney, fmtMultiple, fmtNumber, fmtPercent, fmtYoY } from "@/lib/format";
import {
  DEFAULT_METRIC_COLUMN_IDS,
  OPTIONAL_COLUMN_IDS,
  SCREENER_COLUMN_LABELS,
  type ScreenerColumnId,
  useScreenerColumns,
  visibleMetricColumnIds,
} from "@/lib/screenerColumns";
import { applyResultFilters, useScreenerResultFilters } from "@/lib/screenerResultFilters";
import { ScreenerResultFilters } from "@/components/ScreenerResultFilters";

const PREFIX_COL_COUNT = 8; // ticker through mkt cap
/** Rows rendered before "Show more" — keeps the DOM small for huge result sets. */
const PAGE_SIZE = 200;

export type ScreenerResultsNavigation = {
  contextId: string;
  backHref: string;
  backLabel: string;
};

/** A column derived from the filters a screen actually ran with. */
export type ScreenColumn = {
  key: string;
  label: string;
  kind: "pct" | "money" | "num" | "count";
};

function fmtScreenValue(v: unknown, kind: ScreenColumn["kind"]): string {
  const n = typeof v === "number" && Number.isFinite(v) ? v : null;
  if (kind === "money") return fmtMoney(n);
  if (kind === "pct") return fmtPercent(n);
  if (kind === "count") return fmtNumber(n, 0);
  return fmtMultiple(n);
}

export function ScreenerResultsTable({
  rows,
  showColumnPicker = true,
  showResultFilters = true,
  navigation,
  onTickerSelect,
  screenColumns,
  filterScope,
}: {
  rows: any[];
  showColumnPicker?: boolean;
  showResultFilters?: boolean;
  /** Enables prev/next on equity sheets without returning to the table. */
  navigation?: ScreenerResultsNavigation;
  onTickerSelect?: (ticker: string, rowIndex: number) => void;
  /** When set, show ONLY these filter-derived columns after Ticker/Name. */
  screenColumns?: ScreenColumn[];
  /** Isolates client-side refine filters to this result set. */
  filterScope?: string;
}) {
  const { optionalVisible, toggleOptional } = useScreenerColumns();
  const filterStore = useScreenerResultFilters();
  const rules = filterScope
    ? filterStore.rulesByScope[filterScope] ?? []
    : filterStore.rules;
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);
  const [sort, setSort] = useState<{ key: string; dir: "asc" | "desc" } | null>(null);
  const filteredRows = useMemo(
    () => applyResultFilters(rows as Record<string, unknown>[], rules),
    [rows, rules],
  );
  const sortedRows = useMemo(() => {
    if (!sort) return filteredRows;
    const { key, dir } = sort;
    const factor = dir === "asc" ? 1 : -1;
    const val = (r: any) => r?.[key];
    return [...filteredRows].sort((a, b) => {
      const av = val(a);
      const bv = val(b);
      const aNull = av == null || av === "" || (typeof av === "number" && !Number.isFinite(av));
      const bNull = bv == null || bv === "" || (typeof bv === "number" && !Number.isFinite(bv));
      if (aNull && bNull) return 0;
      if (aNull) return 1; // nulls always sort last
      if (bNull) return -1;
      if (typeof av === "number" && typeof bv === "number") return (av - bv) * factor;
      return String(av).localeCompare(String(bv)) * factor;
    });
  }, [filteredRows, sort]);
  const renderedRows = useMemo(
    () => (sortedRows.length > visibleCount ? sortedRows.slice(0, visibleCount) : sortedRows),
    [sortedRows, visibleCount],
  );
  // Click a column: descending → ascending → off.
  const toggleSort = (key: string) =>
    setSort((cur) =>
      !cur || cur.key !== key
        ? { key, dir: "desc" }
        : cur.dir === "desc"
          ? { key, dir: "asc" }
          : null,
    );
  const metricColumns = useMemo(
    () => visibleMetricColumnIds(optionalVisible),
    [optionalVisible],
  );
  // An explicitly supplied empty list still means "screen columns only".
  // Do not replace it with the unrelated generic screener columns.
  const screenMode = screenColumns !== undefined;
  const colCount = screenMode
    ? 2 + (screenColumns?.length ?? 0)
    : PREFIX_COL_COUNT + metricColumns.length;

  useEffect(() => {
    if (!navigation || filteredRows.length === 0) return;
    persistResultNavContext(navigation.contextId, {
      tickers: filteredRows.map((r) => String(r.ticker || "")),
      backHref: navigation.backHref,
      backLabel: navigation.backLabel,
    });
  }, [navigation, filteredRows]);

  return (
    <div className="space-y-2">
      {showResultFilters && rows.length > 0 && (
        <ScreenerResultFilters
          totalRows={rows.length}
          filteredRows={filteredRows.length}
          scope={filterScope}
        />
      )}
      {showColumnPicker && !screenMode && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-[var(--border)] px-4 py-2">
          <span className="text-[10px] uppercase tracking-widest text-[var(--text-fade)]">
            After Mkt Cap
          </span>
          {DEFAULT_METRIC_COLUMN_IDS.map((id) => (
            <span
              key={id}
              className="text-[11px] text-[var(--text-dim)]"
              title="Always shown"
            >
              {SCREENER_COLUMN_LABELS[id]}
            </span>
          ))}
          <span className="mx-1 text-[var(--border-strong)]">|</span>
          <span className="text-[10px] uppercase tracking-widest text-[var(--text-fade)]">
            Add columns
          </span>
          {OPTIONAL_COLUMN_IDS.map((id) => {
            const on = optionalVisible.includes(id);
            return (
              <button
                key={id}
                type="button"
                onClick={() => toggleOptional(id)}
                className={`rounded-md border px-2 py-0.5 text-[11px] transition-colors ${
                  on
                    ? "border-brand-500 bg-brand-500/15 text-white"
                    : "border-[var(--border)] text-[var(--text-dim)] hover:border-[var(--border-strong)] hover:text-white"
                }`}
              >
                {SCREENER_COLUMN_LABELS[id]}
              </button>
            );
          })}
        </div>
      )}
      <div className="w-full" role="region" aria-label="Screen results table">
        <table
          className={`w-full border-separate border-spacing-0 text-sm ${
            screenMode ? "" : "min-w-[900px]"
          }`}
        >
          <thead>
            <tr className="text-[var(--text-dim)]">
              <Th sortKey="ticker" sort={sort} onSort={toggleSort}>Ticker</Th>
              <Th sortKey="name" sort={sort} onSort={toggleSort}>Name</Th>
              {screenMode ? (
                screenColumns!.map((col) => (
                  <Th key={col.key} align="right" sortKey={col.key} sort={sort} onSort={toggleSort}>
                    {col.label}
                  </Th>
                ))
              ) : (
                <>
                  <Th align="right" sortKey="price" sort={sort} onSort={toggleSort}>Price</Th>
                  <Th align="right" sortKey="price_to_sma200" sort={sort} onSort={toggleSort}>P / 200 DMA</Th>
                  <Th align="right" sortKey="fifty_two_week_low" sort={sort} onSort={toggleSort}>52w Low</Th>
                  <Th align="right" sortKey="pct_above_52w_low" sort={sort} onSort={toggleSort}>Above 52w Low</Th>
                  <Th align="right" sortKey="range_position_52w" sort={sort} onSort={toggleSort}>52w Range</Th>
                  <Th align="right" sortKey="market_cap" sort={sort} onSort={toggleSort}>Mkt Cap</Th>
                  {metricColumns.map((id) => (
                    <MetricTh key={id} id={id} sort={sort} onSort={toggleSort} />
                  ))}
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {filteredRows.length === 0 && (
              <tr>
                <td colSpan={colCount} className="px-4 py-10 text-center text-sm text-[var(--text-dim)]">
                  {rows.length === 0
                    ? "No rows passed. Try loosening the filters."
                    : "No rows match your refine filters."}
                </td>
              </tr>
            )}
            {renderedRows.map((row: any, rowIndex: number) => (
              <tr
                key={row.ticker}
                className="border-b border-[var(--border)] hover:bg-[var(--bg-elev-2)]/60"
              >
                <Td>
                  {onTickerSelect ? (
                    <button
                      type="button"
                      onClick={() => onTickerSelect(String(row.ticker || ""), rowIndex)}
                      className="font-mono font-semibold text-white hover:text-brand-300"
                    >
                      {row.ticker}
                    </button>
                  ) : (
                    <Link
                      href={
                        navigation
                          ? stockHref(row.ticker, navigation.contextId, rowIndex)
                          : `/stock/${row.ticker}`
                      }
                      className="font-mono font-semibold text-white hover:text-brand-300"
                    >
                      {row.ticker}
                    </Link>
                  )}
                </Td>
                <Td>
                  <span className="truncate text-[var(--text-dim)]">{row.name}</span>
                </Td>
                {screenMode ? (
                  screenColumns!.map((col) => (
                    <Td key={col.key} align="right">
                      {fmtScreenValue(row[col.key], col.kind)}
                    </Td>
                  ))
                ) : (
                  <>
                    <Td align="right">{fmtMoney(row.price)}</Td>
                    <Td align="right">
                      {row.price_to_sma200 != null && Number.isFinite(row.price_to_sma200)
                        ? row.price_to_sma200.toFixed(3)
                        : "—"}
                    </Td>
                    <Td align="right">{fmtMoney(row.fifty_two_week_low)}</Td>
                    <Td align="right">{fmtPercent(row.pct_above_52w_low)}</Td>
                    <Td align="right">{fmtPercent(row.range_position_52w)}</Td>
                    <Td align="right">{fmtMoney(row.market_cap)}</Td>
                    {metricColumns.map((id) => (
                      <MetricTd key={id} id={id} row={row} />
                    ))}
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {filteredRows.length > renderedRows.length && (
        <div className="flex items-center justify-center gap-3 border-t border-[var(--border)] px-4 py-3 text-xs text-[var(--text-dim)]">
          <span>
            Showing {renderedRows.length.toLocaleString()} of {filteredRows.length.toLocaleString()} rows
          </span>
          <button
            type="button"
            onClick={() => setVisibleCount((c) => c + 1000)}
            className="rounded-md border border-[var(--border)] px-2.5 py-1 transition-colors hover:text-white"
          >
            Show 1,000 more
          </button>
          <button
            type="button"
            onClick={() => setVisibleCount(filteredRows.length)}
            className="rounded-md border border-[var(--border)] px-2.5 py-1 transition-colors hover:text-white"
          >
            Show all
          </button>
        </div>
      )}
    </div>
  );
}

function MetricTh({
  id,
  sort,
  onSort,
}: {
  id: ScreenerColumnId;
  sort?: { key: string; dir: "asc" | "desc" } | null;
  onSort?: (key: string) => void;
}) {
  const label = SCREENER_COLUMN_LABELS[id];
  const center = id === "spinoff_curated" || id === "hf_ideas_q4_2025";
  return (
    <Th align={center ? "center" : "right"} sortKey={id} sort={sort} onSort={onSort}>
      {label}
    </Th>
  );
}

function MetricTd({ id, row }: { id: ScreenerColumnId; row: any }) {
  const center = id === "spinoff_curated" || id === "hf_ideas_q4_2025";
  return (
    <Td align={center ? "center" : "right"}>
      <MetricCell id={id} row={row} />
    </Td>
  );
}

function MetricCell({ id, row }: { id: ScreenerColumnId; row: any }) {
  switch (id) {
    case "ncav_to_market_cap":
      return <>{fmtMultiple(row.ncav_to_market_cap)}</>;
    case "roe":
      return <>{fmtPercent(row.roe)}</>;
    case "revenue_3y":
      return <>{fmtYoY(row.revenue_3y)}</>;
    case "pe_ttm":
      return <>{fmtMultiple(row.pe_ttm)}</>;
    case "p_book":
      return <>{fmtMultiple(row.p_book)}</>;
    case "p_fcf":
      return <>{fmtMultiple(row.p_fcf)}</>;
    case "roic":
      return <>{fmtPercent(row.roic)}</>;
    case "fcf_margin":
      return <>{fmtPercent(row.fcf_margin)}</>;
    case "fcf_5y":
      return <>{fmtYoY(row.fcf_5y)}</>;
    case "fcf_positive_yoy_years":
      return <>{row.fcf_positive_yoy_years ?? "—"}</>;
    case "price_return_5y":
      return <>{fmtYoY(row.price_return_5y)}</>;
    case "fcf_to_ni":
      return <>{fmtPercent(row.fcf_to_ni)}</>;
    case "peg":
      return (
        <>
          {row.peg != null && Number.isFinite(row.peg) ? row.peg.toFixed(2) : "—"}
        </>
      );
    case "ev_ebit":
      return <>{fmtMultiple(row.ev_ebit)}</>;
    case "ev_ebitda":
      return <>{fmtMultiple(row.ev_ebitda)}</>;
    case "spinoff_curated":
      return row.spinoff_curated != null && Number(row.spinoff_curated) >= 1 ? (
        <span className="text-emerald-400" title="On curated spinoffs list">
          ✓
        </span>
      ) : (
        <span className="text-[var(--text-fade)]">—</span>
      );
    case "hf_ideas_q4_2025":
      return row.hf_ideas_q4_2025 != null && Number(row.hf_ideas_q4_2025) >= 1 ? (
        <span className="text-emerald-400" title="On HF ideas Q4 2025 list">
          ✓
        </span>
      ) : (
        <span className="text-[var(--text-fade)]">—</span>
      );
    default:
      return <>—</>;
  }
}

/** Sticks below TopNav while scrolling (screener + screens pages). */
const STICKY_TH =
  "sticky top-[var(--sticky-below-nav)] z-30 bg-[var(--bg-elev)] px-3 py-2 text-[11px] uppercase tracking-widest shadow-[inset_0_-1px_0_var(--border)]";

function Th({
  children,
  align,
  sortKey,
  sort,
  onSort,
}: {
  children: React.ReactNode;
  align?: "left" | "right" | "center";
  sortKey?: string;
  sort?: { key: string; dir: "asc" | "desc" } | null;
  onSort?: (key: string) => void;
}) {
  const alignment =
    align === "right" ? "text-right" : align === "center" ? "text-center" : "text-left";
  if (!sortKey || !onSort) {
    return <th className={`${STICKY_TH} ${alignment}`}>{children}</th>;
  }
  const active = sort?.key === sortKey;
  const arrow = !active ? "↕" : sort?.dir === "desc" ? "↓" : "↑";
  const justify =
    align === "right" ? "justify-end" : align === "center" ? "justify-center" : "justify-start";
  return (
    <th className={`${STICKY_TH} ${alignment}`}>
      <button
        type="button"
        onClick={() => onSort(sortKey)}
        className={`flex w-full items-center gap-1 ${justify} transition-colors hover:text-white ${
          active ? "text-white" : ""
        }`}
        title="Sort by this column"
      >
        {children}
        <span className={`text-[9px] ${active ? "text-brand-300" : "text-[var(--text-fade)]"}`}>
          {arrow}
        </span>
      </button>
    </th>
  );
}

function Td({
  children,
  align,
}: {
  children: React.ReactNode;
  align?: "left" | "right" | "center";
}) {
  const alignment =
    align === "right" ? "text-right" : align === "center" ? "text-center" : "text-left";
  return <td className={`tnum px-3 py-2 ${alignment}`}>{children}</td>;
}
