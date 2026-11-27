"use client";

import { useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { getStock, type StockDetail } from "@/lib/api";
import { AsFiledStatements } from "@/components/AsFiledStatements";
import { CompanyBrief } from "@/components/CompanyBrief";
import { TearSheet } from "@/components/TearSheet";

export type SheetFlipItem = {
  ticker: string;
  label?: string | null;
};

export function SheetFlipView({
  items,
  initialTicker,
  emptyMessage = "No tickers available.",
  flippable = true,
}: {
  items: SheetFlipItem[];
  initialTicker?: string | null;
  emptyMessage?: string;
  flippable?: boolean;
}) {
  const normalizedItems = useMemo(() => {
    const seen = new Set<string>();
    return items
      .map((item) => ({
        ticker: String(item.ticker || "").trim().toUpperCase(),
        label: item.label ?? null,
      }))
      .filter((item) => {
        if (!item.ticker || seen.has(item.ticker)) return false;
        seen.add(item.ticker);
        return true;
      });
  }, [items]);
  const tickersKey = normalizedItems.map((item) => item.ticker).join("|");
  const [extraItems, setExtraItems] = useState<SheetFlipItem[]>([]);
  const displayItems = useMemo(
    () => [...normalizedItems, ...extraItems],
    [extraItems, normalizedItems],
  );
  const [activeIndex, setActiveIndex] = useState(0);
  const [state, setState] = useState<
    | { status: "idle" }
    | { status: "loading"; ticker: string }
    | { status: "ready"; ticker: string; data: StockDetail }
    | { status: "error"; ticker: string; message: string }
  >({ status: "idle" });

  useEffect(() => {
    setExtraItems([]);
  }, [tickersKey]);

  useEffect(() => {
    if (normalizedItems.length === 0) {
      setActiveIndex(0);
      return;
    }
    const requested = initialTicker?.toUpperCase();
    const requestedIndex = requested
      ? normalizedItems.findIndex((item) => item.ticker === requested)
      : -1;
    setActiveIndex((current) => {
      if (requestedIndex >= 0) return requestedIndex;
      return Math.min(current, normalizedItems.length - 1);
    });
  }, [initialTicker, tickersKey]);

  const activeItem = displayItems[activeIndex] ?? null;
  const activeTicker = activeItem?.ticker ?? null;

  useEffect(() => {
    if (!activeTicker) {
      setState({ status: "idle" });
      return;
    }
    const controller = new AbortController();
    setState({ status: "loading", ticker: activeTicker });
    getStock(activeTicker, { signal: controller.signal })
      .then((data) => setState({ status: "ready", ticker: activeTicker, data }))
      .catch((error: any) => {
        if (controller.signal.aborted) return;
        setState({
          status: "error",
          ticker: activeTicker,
          message: error?.message || "Data unavailable",
        });
      });
    return () => controller.abort();
  }, [activeTicker]);

  useEffect(() => {
    if (!flippable || displayItems.length < 2) return;
    function onKey(event: KeyboardEvent) {
      const tag = (event.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        setActiveIndex((index) => Math.max(0, index - 1));
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        setActiveIndex((index) => Math.min(displayItems.length - 1, index + 1));
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [displayItems.length, flippable]);

  if (normalizedItems.length === 0) {
    return (
      <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] p-8 text-center text-sm text-white">
        {emptyMessage}
      </div>
    );
  }

  const hasPrev = activeIndex > 0;
  const hasNext = activeIndex < displayItems.length - 1;
  const toolbarControls =
    flippable && displayItems.length > 1 ? (
      <div className="flex items-center justify-center gap-1.5">
        <button
          type="button"
          disabled={!hasPrev}
          onClick={() => setActiveIndex((index) => Math.max(0, index - 1))}
          className="inline-flex items-center gap-1 rounded-full border border-[var(--border)] px-2.5 py-1 text-[11px] text-white hover:bg-[var(--bg-elev-2)] disabled:cursor-not-allowed disabled:opacity-40"
        >
          <ChevronLeft className="h-3.5 w-3.5" />
          Prev
        </button>
        <span className="min-w-[4rem] text-center font-mono text-[11px] text-white">
          {activeIndex + 1} / {displayItems.length}
        </span>
        <button
          type="button"
          disabled={!hasNext}
          onClick={() => setActiveIndex((index) => Math.min(displayItems.length - 1, index + 1))}
          className="inline-flex items-center gap-1 rounded-full border border-[var(--border)] px-2.5 py-1 text-[11px] text-white hover:bg-[var(--bg-elev-2)] disabled:cursor-not-allowed disabled:opacity-40"
        >
          Next
          <ChevronRight className="h-3.5 w-3.5" />
        </button>
      </div>
    ) : null;

  return (
    <section>
      {state.status === "loading" || state.status === "idle" ? (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] p-10 text-center text-sm text-white">
          Loading {activeTicker}...
        </div>
      ) : state.status === "error" ? (
        <div className="rounded-lg border border-red-500/30 bg-red-950/20 p-10 text-center text-sm text-red-200">
          {state.message}
        </div>
      ) : (
        <div className="space-y-6">
          <TearSheet data={state.data} showExternalLink={false} toolbarControls={toolbarControls} />
          {state.data.peers?.length ? (
            <div className="card p-4">
              <div className="mb-2 font-mono text-[10px] uppercase tracking-[0.16em] text-white">
                Similar Stocks
              </div>
              <div className="flex flex-wrap gap-1.5">
                {state.data.peers.slice(0, 12).map((peer) => (
                  <button
                    key={peer}
                    type="button"
                    onClick={() => {
                      const ticker = peer.trim().toUpperCase();
                      const existingIndex = displayItems.findIndex(
                        (item) => item.ticker === ticker,
                      );
                      if (existingIndex >= 0) {
                        setActiveIndex(existingIndex);
                        return;
                      }
                      setExtraItems((current) => [...current, { ticker }]);
                      setActiveIndex(displayItems.length);
                    }}
                    className="mono rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)] px-2 py-0.5 text-xs text-white hover:border-[var(--border-strong)]"
                  >
                    {peer}
                  </button>
                ))}
              </div>
            </div>
          ) : null}
          {state.data.as_filed ? <AsFiledStatements data={state.data.as_filed} /> : null}
          <CompanyBrief company={state.data.company} />
          <div className="mono text-center text-[10px] uppercase tracking-[0.22em] text-white">
            Not investment advice
          </div>
        </div>
      )}
    </section>
  );
}
