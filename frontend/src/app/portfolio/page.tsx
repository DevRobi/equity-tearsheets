"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Star, Trash2 } from "lucide-react";
import { usePortfolio } from "@/lib/portfolio";
import { useAuth } from "@/lib/auth";
import { getStock, type StockDetail } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import { ThesisEditor } from "@/components/ThesisEditor";
import { ListSheetToggle, type ListSheetMode } from "@/components/ListSheetToggle";
import { SheetFlipView } from "@/components/SheetFlipView";

export default function PortfolioPage() {
  return (
    <Suspense fallback={null}>
      <PortfolioInner />
    </Suspense>
  );
}

function PortfolioInner() {
  const sp = useSearchParams();
  const { positions, add, remove, setThesis, setAddedPrice, setRating, setTag, hydrateFromServer } =
    usePortfolio();
  const { user, token, hydrated: authHydrated } = useAuth();
  const [mounted, setMounted] = useState(false);
  const [rows, setRows] = useState<Record<string, StockDetail | null>>({});
  const [loading, setLoading] = useState(false);
  const [mode, setMode] = useState<ListSheetMode>("list");
  const [selectedTicker, setSelectedTicker] = useState<string | null>(null);
  const positionTickersKey = useMemo(
    () => positions.map((position) => position.ticker).join("|"),
    [positions],
  );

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
    shared
      .split(",")
      .map((t) => t.trim().toUpperCase())
      .filter(Boolean)
      .forEach((t) => add(t));
  }, [mounted, add, sp]);

  useEffect(() => {
    if (!mounted || positions.length === 0) {
      setRows({});
      return;
    }
    let cancelled = false;
    setLoading(true);
    Promise.all(
      positions.map(async (position) => {
        try {
          const detail = await getStock(position.ticker);
          return [position.ticker, detail] as const;
        } catch {
          return [position.ticker, null] as const;
        }
      }),
    ).then((pairs) => {
      if (cancelled) return;
      const next: Record<string, StockDetail | null> = {};
      for (const [ticker, detail] of pairs) {
        next[ticker] = detail;
        // Backfill the added price for positions saved before it was tracked,
        // so "return since added" has a baseline (uses current price as t0).
        const pos = positions.find((p) => p.ticker === ticker);
        const livePrice = detail?.quote?.price;
        if (pos && (pos.addedPrice == null) && typeof livePrice === "number" && livePrice > 0) {
          setAddedPrice(ticker, livePrice);
        }
      }
      setRows(next);
      setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [mounted, positionTickersKey]);

  if (!mounted) return null;

  const sheetItems = positions.map((position) => ({
    ticker: position.ticker,
    label: rows[position.ticker]?.company?.name ?? position.tag ?? null,
  }));
  const activeSheetTicker = selectedTicker ?? positions[0]?.ticker ?? null;

  return (
    <div className="space-y-8 animate-rise">
      <div>
        <h1 className="display text-4xl leading-[1.05] tracking-tight-2 md:text-5xl">
          Current positions
        </h1>
        {positions.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <ListSheetToggle mode={mode} onChange={setMode} />
            <button
              type="button"
              onClick={async () => {
                const tickers = positions.map((p) => p.ticker);
                const base = `${window.location.origin}/portfolio`;
                const url = user?.id
                  ? `${base}?u=${user.id}`
                  : `${base}?t=${encodeURIComponent(tickers.join(","))}`;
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

      {positions.length === 0 ? (
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--bg-elev)] p-16 text-center">
          <div className="eyebrow">Empty</div>
          <p className="mt-4 text-[var(--text-dim)]">
            Add a stock from its equity sheet to start building your portfolio list.
          </p>
          <Link href="/search" className="pill mt-6 inline-flex">
            Search tickers
          </Link>
        </div>
      ) : mode === "sheet" ? (
        <SheetFlipView items={sheetItems} initialTicker={activeSheetTicker} />
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full min-w-[900px] text-sm">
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
              {positions.map((position) => {
                const detail = rows[position.ticker];
                return (
                  <tr
                    key={position.ticker}
                    className="border-b border-[var(--border)] hover:bg-[var(--bg-elev-2)]/60"
                  >
                    <Td>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedTicker(position.ticker);
                          setMode("sheet");
                        }}
                        className="font-mono font-semibold text-white"
                      >
                        {position.ticker}
                      </button>
                      {detail?.company?.name && (
                        <div className="truncate text-xs text-[var(--text-dim)]">
                          {detail.company.name}
                        </div>
                      )}
                    </Td>
                    <Td>
                      <div className="flex items-center gap-0.5">
                        {Array.from({ length: 5 }).map((_, i) => {
                          const filled = (position.rating ?? 0) >= i + 1;
                          return (
                            <button
                              key={i}
                              type="button"
                              onClick={() => setRating(position.ticker, i + 1)}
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
                        value={position.tag ?? ""}
                        onChange={(e) => setTag(position.ticker, e.target.value)}
                        placeholder="e.g. Compounder"
                        className="w-40 rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)] px-2 py-1 text-xs text-white outline-none focus:border-brand-500"
                      />
                    </Td>
                    <Td>
                      <ThesisEditor
                        ticker={position.ticker}
                        companyName={detail?.company?.name}
                        value={position.thesis ?? ""}
                        onChange={(value) => setThesis(position.ticker, value)}
                        triggerClassName="w-full min-w-[320px]"
                      />
                    </Td>
                    <Td align="right">{formatDate(position.addedAt)}</Td>
                    <Td align="right">
                      <ReturnSinceAdded
                        addedPrice={position.addedPrice}
                        currentPrice={detail?.quote?.price}
                        loading={loading && !detail}
                      />
                    </Td>
                    <Td align="right">
                      <RemoveBtn onClick={() => remove(position.ticker)} />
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
      title="Delete position"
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
  return <td className={`tnum px-3 py-2 ${align === "right" ? "text-right" : "text-left"}`}>{children}</td>;
}
