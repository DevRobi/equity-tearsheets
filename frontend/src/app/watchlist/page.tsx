"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Star, Trash2 } from "lucide-react";
import { useWatchlist } from "@/lib/watchlist";
import { useAuth } from "@/lib/auth";
import { getStock, type StockDetail } from "@/lib/api";
import { ThesisEditor } from "@/components/ThesisEditor";
import { fmtMoney } from "@/lib/format";
import { ListSheetToggle, type ListSheetMode } from "@/components/ListSheetToggle";
import { SheetFlipView } from "@/components/SheetFlipView";

export default function WatchlistPage() {
  return (
    <Suspense fallback={null}>
      <WatchlistInner />
    </Suspense>
  );
}

function WatchlistInner() {
  const sp = useSearchParams();
  const {
    tickers,
    theses,
    meta,
    entry,
    remove,
    set: setWatchlist,
    setThesis,
    setRating,
    setTag,
    setAddedPrice,
    hydrateFromServer,
  } = useWatchlist();
  const { token, hydrated: authHydrated } = useAuth();
  const [mounted, setMounted] = useState(false);
  const [rows, setRows] = useState<Record<string, StockDetail | null>>({});
  const [loading, setLoading] = useState(false);
  const [mode, setMode] = useState<ListSheetMode>("list");
  const [selectedTicker, setSelectedTicker] = useState<string | null>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted || !authHydrated) return;
    void hydrateFromServer();
  }, [authHydrated, hydrateFromServer, mounted, token]);

  useEffect(() => {
    if (!mounted) return;
    const shared = sp.get("t");
    if (!shared) return;
    const parsed = shared
      .split(",")
      .map((t) => t.trim().toUpperCase())
      .filter(Boolean);
    if (parsed.length > 0) setWatchlist(parsed);
  }, [mounted, setWatchlist, sp]);

  useEffect(() => {
    if (!mounted || tickers.length === 0) {
      setRows({});
      return;
    }
    let cancelled = false;
    setLoading(true);
    Promise.all(
      tickers.map(async (t) => {
        try {
          const d = await getStock(t);
          return [t, d] as const;
        } catch {
          return [t, null] as const;
        }
      }),
    ).then((pairs) => {
      if (cancelled) return;
      const r: Record<string, StockDetail | null> = {};
      for (const [t, d] of pairs) {
        r[t] = d;
        // Backfill the entry price for tickers added before it was tracked,
        // so "return since added" has a baseline (uses current price as t0).
        const livePrice = d?.quote?.price;
        if (entry[t]?.addedPrice == null && typeof livePrice === "number" && livePrice > 0) {
          setAddedPrice(t, livePrice);
        }
      }
      setRows(r);
      setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [mounted, tickers]);

  if (!mounted) return null;

  const sheetItems = tickers.map((ticker) => ({
    ticker,
    label: rows[ticker]?.company?.name ?? meta[ticker]?.tag ?? null,
  }));
  const activeSheetTicker = selectedTicker ?? tickers[0] ?? null;

  return (
    <div className="space-y-8 animate-rise">
      <div>
        <h1 className="display text-4xl leading-[1.05] tracking-tight-2 md:text-5xl">
          Potential positions
        </h1>
        {tickers.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <ListSheetToggle mode={mode} onChange={setMode} />
            <button
              type="button"
              onClick={async () => {
                const url = `${window.location.origin}/watchlist?t=${encodeURIComponent(tickers.join(","))}`;
                try {
                  await navigator.clipboard.writeText(url);
                } catch {}
              }}
              className="rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)] px-3 py-1.5 text-xs text-white hover:border-[var(--border-strong)]"
            >
              Copy share link
            </button>
          </div>
        )}
        <div className="hairline mt-8" />
      </div>

      {tickers.length === 0 ? (
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--bg-elev)] p-16 text-center">
          <div className="eyebrow">Empty</div>
          <p className="mt-4 text-[var(--text-dim)]">
            Star a ticker on any equity sheet to add it here.
          </p>
          <Link href="/search" className="pill mt-6 inline-flex">
            Search tickers
          </Link>
        </div>
      ) : mode === "sheet" ? (
        <SheetFlipView items={sheetItems} initialTicker={activeSheetTicker} />
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] text-[var(--text-dim)]">
                <Th>Ticker</Th>
                <Th>Conviction</Th>
                <Th>Tag</Th>
                <Th>Thesis</Th>
                <Th align="right">Added</Th>
                <Th align="right">Return since added</Th>
                <Th />
              </tr>
            </thead>
            <tbody>
              {tickers.map((t) => {
                const d = rows[t];
                if (!d) {
                  return (
                    <tr key={t} className="border-b border-[var(--border)]">
                      <Td>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedTicker(t);
                            setMode("sheet");
                          }}
                          className="font-mono font-semibold text-white"
                        >
                          {t}
                        </button>
                      </Td>
                      <td colSpan={5} className="px-3 py-2 text-center text-[var(--text-dim)]">
                        {loading ? "Loading…" : "Data unavailable"}
                      </td>
                      <Td align="right">
                        <RemoveBtn onClick={() => remove(t)} />
                      </Td>
                    </tr>
                  );
                }
                return (
                  <tr key={t} className="border-b border-[var(--border)] hover:bg-[var(--bg-elev-2)]/60">
                    <Td>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedTicker(t);
                          setMode("sheet");
                        }}
                        className="font-mono font-semibold text-white"
                      >
                        {t}
                      </button>
                      <div className="truncate text-xs text-[var(--text-dim)]">
                        {d.company.name}
                      </div>
                    </Td>
                    <Td>
                      <div className="flex items-center gap-0.5">
                        {Array.from({ length: 5 }).map((_, i) => {
                          const filled = (meta[t]?.rating ?? 0) >= i + 1;
                          return (
                            <button
                              key={i}
                              type="button"
                              onClick={() => setRating(t, i + 1)}
                              className="text-[var(--text-fade)] hover:text-amber-300"
                              aria-label={`Set ${i + 1} star rating`}
                            >
                              <Star
                                className={`h-3.5 w-3.5 ${filled ? "fill-amber-300 text-amber-300" : ""}`}
                              />
                            </button>
                          );
                        })}
                      </div>
                    </Td>
                    <Td>
                      <input
                        value={meta[t]?.tag ?? ""}
                        onChange={(e) => setTag(t, e.target.value)}
                        placeholder="e.g. Compounder"
                        className="w-40 rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)] px-2 py-1 text-xs text-white outline-none focus:border-brand-500"
                      />
                    </Td>
                    <Td>
                      <ThesisEditor
                        ticker={t}
                        companyName={d.company.name}
                        value={theses[t] ?? ""}
                        onChange={(value) => setThesis(t, value)}
                        triggerClassName="w-full min-w-[320px]"
                      />
                    </Td>
                    <Td align="right">
                      {entry[t]?.addedAt ? (
                        formatDate(entry[t].addedAt)
                      ) : (
                        <span className="text-[var(--text-fade)]">—</span>
                      )}
                    </Td>
                    <Td align="right">
                      <ReturnSinceAdded
                        addedPrice={entry[t]?.addedPrice}
                        currentPrice={d.quote.price}
                        loading={loading && !d}
                      />
                    </Td>
                    <Td align="right">
                      <RemoveBtn onClick={() => remove(t)} />
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function formatDate(timestamp: number) {
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(timestamp);
}

function ReturnSinceAdded({
  addedPrice,
  currentPrice,
  loading,
}: {
  addedPrice?: number | null;
  currentPrice?: number | null;
  loading: boolean;
}) {
  if (loading) return <span className="text-[var(--text-dim)]">Loading…</span>;
  if (
    addedPrice == null ||
    !(addedPrice > 0) ||
    currentPrice == null ||
    !(currentPrice > 0)
  ) {
    return <span className="text-[var(--text-fade)]">—</span>;
  }
  const ret = (currentPrice - addedPrice) / addedPrice;
  const up = ret >= 0;
  const pct = `${up ? "+" : ""}${(ret * 100).toFixed(1)}%`;
  return (
    <span>
      <span className={up ? "text-emerald-300" : "text-red-300"}>{pct}</span>
      <span className="ml-2 text-xs text-[var(--text-fade)]">
        {fmtMoney(addedPrice)} → {fmtMoney(currentPrice)}
      </span>
    </span>
  );
}

function RemoveBtn({ onClick }: { onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="rounded p-1 text-[var(--text-fade)] hover:bg-[var(--bg-elev-2)] hover:text-red-400"
      title="Remove"
    >
      <Trash2 className="h-3.5 w-3.5" />
    </button>
  );
}

function Th({ children, align }: { children?: React.ReactNode; align?: "left" | "right" }) {
  return (
    <th
      className={`px-3 py-2 ${align === "right" ? "text-right" : "text-left"} text-[11px] uppercase tracking-widest`}
    >
      {children}
    </th>
  );
}

function Td({ children, align }: { children: React.ReactNode; align?: "left" | "right" }) {
  return (
    <td className={`tnum px-3 py-2 ${align === "right" ? "text-right" : "text-left"}`}>{children}</td>
  );
}
