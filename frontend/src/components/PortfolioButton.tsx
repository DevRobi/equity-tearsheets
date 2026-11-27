"use client";

import { useEffect, useState } from "react";
import { Briefcase } from "lucide-react";
import { usePortfolio } from "@/lib/portfolio";
import { DEMO_DISABLED_MSG, IS_DEMO } from "@/lib/demo";

export function PortfolioButton({
  ticker,
  price,
}: {
  ticker: string;
  price?: number | null;
}) {
  const { positions, add, remove } = usePortfolio();
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);

  const inPortfolio =
    mounted && positions.some((position) => position.ticker === ticker.toUpperCase());

  return (
    <button
      onClick={() => (inPortfolio ? remove(ticker) : add(ticker, price ?? null))}
      disabled={IS_DEMO}
      title={IS_DEMO ? DEMO_DISABLED_MSG : undefined}
      className={`rounded-md disabled:cursor-not-allowed disabled:opacity-50 border border-[var(--border)] px-2.5 py-1.5 text-xs transition-colors ${
        inPortfolio
          ? "border-emerald-700 bg-emerald-500/10 text-emerald-300"
          : "bg-[var(--bg-elev)] text-[var(--text-dim)] hover:text-white"
      }`}
    >
      <span className="flex items-center gap-1.5">
        <Briefcase className="h-3.5 w-3.5" />
        {inPortfolio ? "Portfolio" : "Add to Portfolio"}
      </span>
    </button>
  );
}
