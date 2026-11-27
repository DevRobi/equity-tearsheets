"use client";

import Link from "next/link";
import { Star } from "lucide-react";
import { getStock, type StockDetail } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import type { PortfolioPosition } from "@/lib/portfolio";
import { useEffect, useMemo, useState } from "react";

export type FollowedPosition = {
  ticker: string;
  addedAt: number;
  thesis?: string;
  addedPrice?: number | null;
  rating?: number;
  tag?: string;
};

export function FollowedPortfolioTable({
  positions,
  subtitle,
}: {
  positions: FollowedPosition[];
  subtitle?: string;
}) {
  const [rows, setRows] = useState<Record<string, StockDetail | null>>({});
  const [loading, setLoading] = useState(false);
  const tickersKey = useMemo(
    () => positions.map((p) => p.ticker).join("|"),
    [positions],
  );

  useEffect(() => {
    if (positions.length === 0) {
      setRows({});
      return;
    }
    let cancelled = false;
    setLoading(true);
    Promise.all(
      positions.map(async (p) => {
        try {
          return [p.ticker, await getStock(p.ticker)] as const;
        } catch {
          return [p.ticker, null] as const;
        }
      }),
    ).then((pairs) => {
      if (cancelled) return;
      const next: Record<string, StockDetail | null> = {};
      for (const [t, d] of pairs) next[t] = d;
      setRows(next);
      setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [tickersKey]);

  if (positions.length === 0) {
    return (
      <p className="px-4 py-6 text-center text-sm text-[var(--text-dim)]">
        {subtitle ?? "No positions in this portfolio yet."}
      </p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[900px] text-sm">
        <thead>
          <tr className="border-b border-[var(--border)] text-[var(--text-dim)]">
            <Th>Ticker</Th>
            <Th>Conviction</Th>
            <Th>Tag</Th>
            <Th>Thesis</Th>
            <Th align="right">Added</Th>
            <Th align="right">Return since added</Th>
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
                  <Link
                    href={`/stock/${position.ticker}`}
                    className="font-mono font-semibold text-white"
                  >
                    {position.ticker}
                  </Link>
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
                        <Star
                          key={i}
                          className={`h-3.5 w-3.5 ${filled ? "fill-amber-300 text-amber-300" : "text-[var(--text-fade)]"}`}
                        />
                      );
                    })}
                  </div>
                </Td>
                <Td>
                  <span className="text-xs text-[var(--text-dim)]">
                    {position.tag?.trim() || "—"}
                  </span>
                </Td>
                <Td>
                  <p className="max-w-md text-xs leading-relaxed text-[var(--text-dim)]">
                    {position.thesis?.trim() || "—"}
                  </p>
                </Td>
                <Td align="right">{formatDate(position.addedAt)}</Td>
                <Td align="right">
                  <ReturnSinceAdded
                    addedPrice={position.addedPrice}
                    currentPrice={detail?.quote?.price}
                    loading={loading && !detail}
                  />
                </Td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Map API / server portfolio rows into table rows. */
export function positionsFromApi(
  rows: {
    ticker: string;
    thesis: string | null;
    rating: number;
    tag: string | null;
    added_at: number | null;
    added_price: number | null;
  }[],
): FollowedPosition[] {
  return rows.map((r) => ({
    ticker: r.ticker,
    addedAt: r.added_at ?? Date.now(),
    thesis: r.thesis ?? undefined,
    rating: r.rating,
    tag: r.tag ?? undefined,
    addedPrice: r.added_price,
  }));
}

/** Map local portfolio store shape into table rows. */
export function positionsFromLocal(positions: PortfolioPosition[]): FollowedPosition[] {
  return positions.map((p) => ({
    ticker: p.ticker,
    addedAt: p.addedAt,
    thesis: p.thesis,
    rating: p.rating,
    tag: p.tag,
    addedPrice: p.addedPrice,
  }));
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
