"use client";

import { useEffect, useMemo, useState } from "react";
import { Search as SearchIcon, X } from "lucide-react";
import { TickerSearch } from "@/components/TickerSearch";
import { SheetFlipView, type SheetFlipItem } from "@/components/SheetFlipView";

type SearchHistoryItem = {
  ticker: string;
  name?: string | null;
  at: number;
};

const HISTORY_KEY = "valueline:search-history";

export default function SearchPage() {
  const [mounted, setMounted] = useState(false);
  const [history, setHistory] = useState<SearchHistoryItem[]>([]);
  const [activeTicker, setActiveTicker] = useState<string | null>(null);

  useEffect(() => {
    setMounted(true);
    try {
      const raw = localStorage.getItem(HISTORY_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) return;
      const clean = parsed
        .map((item) => ({
          ticker: String(item?.ticker || "").toUpperCase(),
          name: typeof item?.name === "string" ? item.name : null,
          at: Number(item?.at) || Date.now(),
        }))
        .filter((item) => item.ticker);
      setHistory(clean.slice(0, 12));
      if (clean[0]?.ticker) setActiveTicker(clean[0].ticker);
    } catch {
      /* ignore malformed history */
    }
  }, []);

  useEffect(() => {
    if (!mounted) return;
    localStorage.setItem(HISTORY_KEY, JSON.stringify(history.slice(0, 12)));
  }, [history, mounted]);

  function selectTicker(ticker: string, name?: string | null) {
    const normalized = ticker.trim().toUpperCase();
    if (!normalized) return;
    setActiveTicker(normalized);
    setHistory((current) => [
      { ticker: normalized, name: name ?? current.find((item) => item.ticker === normalized)?.name ?? null, at: Date.now() },
      ...current.filter((item) => item.ticker !== normalized),
    ].slice(0, 12));
  }

  function clearHistory() {
    setHistory([]);
    localStorage.removeItem(HISTORY_KEY);
  }

  const sheetItems: SheetFlipItem[] = useMemo(
    () => (activeTicker ? [{ ticker: activeTicker, label: history.find((item) => item.ticker === activeTicker)?.name }] : []),
    [activeTicker, history],
  );

  return (
    <div className="space-y-8 animate-rise">
      <div>
        <h1 className="display text-4xl leading-[1.05] tracking-tight-2 md:text-5xl">
          Search equity sheets
        </h1>
        <div className="hairline mt-8" />
      </div>

      <section className="card p-4">
        <div className="mono mb-2 flex items-center gap-2 text-[10px] uppercase tracking-[0.16em] text-white">
          <SearchIcon className="h-3.5 w-3.5" />
          Ticker search
        </div>
        <TickerSearch
          autoFocus
          onSelect={(ticker, result) => selectTicker(ticker, result?.name)}
        />

        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span className="mono text-[10px] uppercase tracking-[0.16em] text-white">
            History
          </span>
          {history.length > 0 ? (
            <>
              {history.map((item) => (
                <button
                  key={item.ticker}
                  type="button"
                  onClick={() => selectTicker(item.ticker, item.name)}
                  className={`rounded-md border px-2.5 py-1 text-xs font-mono transition-colors ${
                    item.ticker === activeTicker
                      ? "border-white bg-white text-black"
                      : "border-[var(--border)] text-white hover:border-[var(--border-strong)]"
                  }`}
                  title={item.name || item.ticker}
                >
                  {item.ticker}
                </button>
              ))}
              <button
                type="button"
                onClick={clearHistory}
                className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] px-2.5 py-1 text-xs text-white hover:border-[var(--border-strong)]"
              >
                <X className="h-3.5 w-3.5" />
                Clear
              </button>
            </>
          ) : (
            <span className="text-sm text-white">No searches yet.</span>
          )}
        </div>
      </section>

      {activeTicker ? (
        <SheetFlipView
          items={sheetItems}
          initialTicker={activeTicker}
          flippable={false}
        />
      ) : (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] p-12 text-center text-sm text-white">
          Search for a ticker to load its equity sheet here.
        </div>
      )}
    </div>
  );
}
