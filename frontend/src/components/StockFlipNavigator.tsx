"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo } from "react";
import { ChevronLeft, ChevronRight, Briefcase, Eye } from "lucide-react";
import { usePortfolio } from "@/lib/portfolio";
import { useWatchlist } from "@/lib/watchlist";
import { demoBlocksTicker } from "@/lib/demo";

/**
 * Flip between the tickers in a list (portfolio or watchlist) like pages in a
 * book while viewing a stock. Renders only when the open ticker belongs to one
 * of those lists. Portfolio takes precedence over watchlist. Suppressed when the
 * screener result navigator is active (?nav=) so arrow keys don't clash.
 */
export function StockFlipNavigator({ ticker }: { ticker: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const fromScreener = searchParams.get("nav") != null;

  // Select stable array references, then derive — returning a fresh array from
  // the selector would make useSyncExternalStore loop infinitely.
  const positions = usePortfolio((s) => s.positions);
  const watchTickers = useWatchlist((s) => s.tickers);
  const portfolioTickers = useMemo(() => positions.map((p) => p.ticker), [positions]);

  const normalized = ticker.toUpperCase();

  // Pick the source list: portfolio first, then watchlist.
  const source = useMemo(() => {
    if (portfolioTickers.includes(normalized)) {
      return { tickers: portfolioTickers, backHref: "/portfolio", label: "Portfolio", icon: "portfolio" as const };
    }
    if (watchTickers.includes(normalized)) {
      return { tickers: watchTickers, backHref: "/watchlist", label: "Watchlist", icon: "watchlist" as const };
    }
    return null;
  }, [portfolioTickers, watchTickers, normalized]);

  const tickers = source?.tickers ?? [];
  const index = source ? tickers.indexOf(normalized) : -1;

  const goTo = useCallback(
    (nextIndex: number) => {
      if (nextIndex < 0 || nextIndex >= tickers.length) return;
      if (demoBlocksTicker(tickers[nextIndex])) return;
      router.push(`/stock/${tickers[nextIndex]}`);
    },
    [tickers, router],
  );

  const active = !!source && index >= 0 && tickers.length >= 2 && !fromScreener;

  useEffect(() => {
    if (!active) return;
    function onKey(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        goTo(index - 1);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        goTo(index + 1);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, index, goTo]);

  if (!active || !source) return null;

  const hasPrev = index > 0;
  const hasNext = index < tickers.length - 1;

  return (
    <div
      className="sticky top-[var(--sticky-below-nav)] z-40 -mx-4 mb-4 border-b border-[var(--border)] bg-[var(--bg)]/95 px-4 py-2.5 backdrop-blur-sm sm:-mx-6 sm:px-6"
      role="navigation"
      aria-label={`${source.label} navigation`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href={source.backHref}
          className="inline-flex items-center gap-1.5 text-xs text-[var(--text-dim)] hover:text-white"
        >
          {source.icon === "portfolio" ? (
            <Briefcase className="h-3.5 w-3.5 shrink-0" />
          ) : (
            <Eye className="h-3.5 w-3.5 shrink-0" />
          )}
          {source.label}
        </Link>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={!hasPrev}
            onClick={() => goTo(index - 1)}
            className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] px-2.5 py-1.5 text-xs text-white hover:bg-[var(--bg-elev-2)] disabled:cursor-not-allowed disabled:opacity-40"
            aria-label="Previous"
          >
            <ChevronLeft className="h-4 w-4" />
            Prev
          </button>
          <span className="min-w-[5rem] text-center font-mono text-xs text-[var(--text-dim)]">
            {index + 1} / {tickers.length}
          </span>
          <button
            type="button"
            disabled={!hasNext}
            onClick={() => goTo(index + 1)}
            className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] px-2.5 py-1.5 text-xs text-white hover:bg-[var(--bg-elev-2)] disabled:cursor-not-allowed disabled:opacity-40"
            aria-label="Next"
          >
            Next
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>

        <span className="hidden text-[10px] text-[var(--text-fade)] sm:inline">
          ← → to flip
        </span>
      </div>
    </div>
  );
}
