"use client";

import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getPrices } from "@/lib/api";
import { fmtMoney } from "@/lib/format";

const RANGES: { id: string; label: string }[] = [
  { id: "1mo", label: "1M" },
  { id: "3mo", label: "3M" },
  { id: "6mo", label: "6M" },
  { id: "ytd", label: "YTD" },
  { id: "1y", label: "1Y" },
  { id: "5y", label: "5Y" },
  { id: "10y", label: "10Y" },
  { id: "max", label: "MAX" },
];

export function PriceChart({
  ticker,
  variant = "card",
}: {
  ticker: string;
  variant?: "card" | "embedded";
}) {
  const [range, setRange] = useState("5y");
  const [data, setData] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    getPrices(ticker, range)
      .then((r) => {
        if (!cancelled) setData(r.series);
      })
      .catch(() => {
        if (!cancelled) setData([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [ticker, range]);

  const first = data.length > 0 ? data[0].close : null;
  const last = data.length > 0 ? data[data.length - 1].close : null;
  const up = first != null && last != null && last >= first;
  const color = up ? "#22c55e" : "#ef4444";

  const embedded = variant === "embedded";

  return (
    <div className={embedded ? "h-full" : "card p-4"}>
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold uppercase tracking-widest text-[var(--text-dim)]">Price</h3>
        <div className="flex flex-wrap gap-1">
          {RANGES.map((r) => (
            <button
              key={r.id}
              onClick={() => setRange(r.id)}
              className={`rounded-md px-2 py-1 text-xs transition-colors ${
                range === r.id
                  ? "bg-[var(--bg-elev-2)] text-white"
                  : "text-[var(--text-dim)] hover:bg-[var(--bg-elev-2)] hover:text-white"
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>
      <div className={`${embedded ? "h-64" : "h-56"} w-full`}>
        {loading ? (
          <div className="grid h-full place-items-center text-sm text-[var(--text-dim)]">Loading…</div>
        ) : data.length === 0 ? (
          <div className="grid h-full place-items-center text-sm text-[var(--text-dim)]">
            No price data available.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data}>
              <defs>
                <linearGradient id="px" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={color} stopOpacity={0.35} />
                  <stop offset="100%" stopColor={color} stopOpacity={0.0} />
                </linearGradient>
              </defs>
              <XAxis
                dataKey="date"
                tick={{ fill: "#64748b", fontSize: 11 }}
                minTickGap={40}
                tickLine={false}
                axisLine={false}
              />
              <YAxis
                dataKey="close"
                domain={["auto", "auto"]}
                tick={{ fill: "#64748b", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                width={50}
                tickFormatter={(v) => fmtMoney(v)}
              />
              <Tooltip
                contentStyle={{
                  background: "#121826",
                  border: "1px solid #222c42",
                  borderRadius: 8,
                  fontSize: 12,
                }}
                labelStyle={{ color: "#94a3b8" }}
                formatter={(v: any) => [fmtMoney(Number(v)), "Close"]}
              />
              <Area
                type="monotone"
                dataKey="close"
                stroke={color}
                strokeWidth={1.6}
                fill="url(#px)"
              />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
