"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo } from "react";
import { ChevronLeft, ChevronRight, List } from "lucide-react";
import {
  getResultNavContext,
  resolveNavIndex,
  stockHref,
} from "@/lib/screenerResultNav";
import { demoBlocksTicker } from "@/lib/demo";

export function StockResultNavigator({ ticker }: { ticker: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const navId = searchParams.get("nav");
  const ctx = useMemo(
    () => (navId ? getResultNavContext(navId) : null),
    [navId, ticker, searchParams.get("i")],
  );

  const index = useMemo(() => {
    if (!ctx) return -1;
    return resolveNavIndex(ctx.tickers, ticker, searchParams.get("i"));
  }, [ctx, ticker, searchParams]);

  const goTo = useCallback(
    (nextIndex: number) => {
      if (!ctx || !navId || nextIndex < 0 || nextIndex >= ctx.tickers.length) return;
      if (demoBlocksTicker(ctx.tickers[nextIndex])) return;
      router.push(stockHref(ctx.tickers[nextIndex], navId, nextIndex));
    },
    [ctx, navId, router],
  );

  useEffect(() => {
    if (!ctx || index < 0) return;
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
  }, [ctx, index, goTo]);

  if (!ctx || !navId || index < 0 || ctx.tickers.length < 2) return null;

  const hasPrev = index > 0;
  const hasNext = index < ctx.tickers.length - 1;

  return (
    <div
      className="sticky top-[var(--sticky-below-nav)] z-40 -mx-4 mb-4 border-b border-[var(--border)] bg-[var(--bg)]/95 px-4 py-2.5 backdrop-blur-sm sm:-mx-6 sm:px-6"
      role="navigation"
      aria-label="Screener results navigation"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href={ctx.backHref}
          className="inline-flex items-center gap-1.5 text-xs text-[var(--text-dim)] hover:text-white"
        >
          <List className="h-3.5 w-3.5 shrink-0" />
          {ctx.backLabel}
        </Link>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={!hasPrev}
            onClick={() => goTo(index - 1)}
            className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] px-2.5 py-1.5 text-xs text-white hover:bg-[var(--bg-elev-2)] disabled:cursor-not-allowed disabled:opacity-40"
            aria-label="Previous stock in screener results"
          >
            <ChevronLeft className="h-4 w-4" />
            Prev
          </button>
          <span className="min-w-[5rem] text-center font-mono text-xs text-[var(--text-dim)]">
            {index + 1} / {ctx.tickers.length}
          </span>
          <button
            type="button"
            disabled={!hasNext}
            onClick={() => goTo(index + 1)}
            className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] px-2.5 py-1.5 text-xs text-white hover:bg-[var(--bg-elev-2)] disabled:cursor-not-allowed disabled:opacity-40"
            aria-label="Next stock in screener results"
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
