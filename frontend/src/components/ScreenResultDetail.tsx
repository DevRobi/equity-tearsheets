"use client";

import type { ReactNode } from "react";
import { useMemo, useState } from "react";
import {
  ScreenerResultsTable,
  type ScreenColumn,
  type ScreenerResultsNavigation,
} from "@/components/ScreenerResultsTable";
import { ListSheetToggle, type ListSheetMode } from "@/components/ListSheetToggle";
import { SheetFlipView } from "@/components/SheetFlipView";

export function ScreenResultDetail({
  title,
  subtitle,
  filters,
  rows,
  navigation,
  actions,
  emptyMessage = "No stocks passed this screen.",
  screenColumns,
}: {
  title: string;
  subtitle?: string;
  filters?: string[];
  rows: any[];
  navigation: ScreenerResultsNavigation;
  actions?: ReactNode;
  emptyMessage?: string;
  /** Restrict list view to the filter-derived columns (after Ticker/Name). */
  screenColumns?: ScreenColumn[];
}) {
  const [mode, setMode] = useState<ListSheetMode>("list");
  const [activeTicker, setActiveTicker] = useState<string | null>(null);
  const tickers = useMemo(
    () => rows.map((row) => String(row?.ticker || "").trim().toUpperCase()).filter(Boolean),
    [rows],
  );
  const sheetItems = useMemo(
    () =>
      rows.map((row) => ({
        ticker: String(row?.ticker || "").trim().toUpperCase(),
        label: row?.name ? String(row.name) : null,
      })),
    [rows],
  );
  const activeSheetTicker = activeTicker ?? tickers[0] ?? null;

  return (
    <div className="card overflow-hidden">
      <div className="border-b border-[var(--border)] p-4">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <div className="eyebrow">Screen detail</div>
            <h2 className="mt-2 text-2xl font-medium tracking-tight text-white">{title}</h2>
            {subtitle && <p className="mt-1 text-sm text-[var(--text-dim)]">{subtitle}</p>}
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <ListSheetToggle mode={mode} onChange={setMode} />
            {actions}
          </div>
        </div>

        <div className="mt-4 grid gap-3 lg:grid-cols-[minmax(0,1fr)_220px]">
          <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] p-3">
            <div className="mono mb-2 text-[10px] uppercase tracking-[0.16em] text-[var(--text-fade)]">
              Filters involved
            </div>
            {filters && filters.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {filters.map((filter) => (
                  <span
                    key={filter}
                    className="rounded-md border border-[var(--border)] bg-black/15 px-2.5 py-1 text-[11px] text-[var(--text-dim)]"
                  >
                    {filter}
                  </span>
                ))}
              </div>
            ) : (
              <p className="text-sm text-[var(--text-dim)]">No filter metadata available.</p>
            )}
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] p-3">
            <div className="mono text-[10px] uppercase tracking-[0.16em] text-[var(--text-fade)]">
              Passed
            </div>
            <div className="mt-2 text-3xl font-medium text-white">{rows.length.toLocaleString()}</div>
            <div className="mt-1 text-xs text-[var(--text-dim)]">stocks</div>
          </div>
        </div>
      </div>

      {rows.length === 0 ? (
        <div className="p-8 text-center text-sm text-[var(--text-dim)]">{emptyMessage}</div>
      ) : mode === "list" ? (
        <ScreenerResultsTable
          rows={rows}
          navigation={navigation}
          screenColumns={screenColumns}
          filterScope={navigation.contextId}
          onTickerSelect={(ticker) => {
            setActiveTicker(ticker);
            setMode("sheet");
          }}
        />
      ) : (
        <div className="p-4">
          <SheetFlipView items={sheetItems} initialTicker={activeSheetTicker} />
        </div>
      )}
    </div>
  );
}
