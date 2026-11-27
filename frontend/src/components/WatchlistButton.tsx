"use client";

import { useEffect, useState } from "react";
import { Star } from "lucide-react";
import { useWatchlist } from "@/lib/watchlist";
import { DEMO_DISABLED_MSG, IS_DEMO } from "@/lib/demo";

export function WatchlistButton({
  ticker,
  price,
}: {
  ticker: string;
  price?: number | null;
}) {
  const { tickers, add, remove } = useWatchlist();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  const on = mounted && tickers.includes(ticker.toUpperCase());
  return (
    <button
      onClick={() => (on ? remove(ticker) : add(ticker, price ?? null))}
      disabled={IS_DEMO}
      title={IS_DEMO ? DEMO_DISABLED_MSG : undefined}
      className={`rounded-md disabled:cursor-not-allowed disabled:opacity-50 border border-[var(--border)] px-2.5 py-1.5 text-xs transition-colors ${
        on
          ? "border-yellow-600 bg-yellow-500/10 text-yellow-300"
          : "bg-[var(--bg-elev)] text-[var(--text-dim)] hover:text-white"
      }`}
    >
      <span className="flex items-center gap-1.5">
        <Star className={`h-3.5 w-3.5 ${on ? "fill-yellow-400" : ""}`} />
        {on ? "Watching" : "Watchlist"}
      </span>
    </button>
  );
}
