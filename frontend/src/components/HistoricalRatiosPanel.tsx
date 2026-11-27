"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getPrices } from "@/lib/api";
import { fmtMoney, fmtPercent, fmtShares } from "@/lib/format";

type Trend = {
  label: string;
  values: { fy: number; value: number }[];
  mean: number | null;
};

type AnnualRow = {
  fy: number;
  revenue: number | null;
  net_income: number | null;
  equity: number | null;
  assets: number | null;
  operating_income: number | null;
  short_term_debt: number | null;
  long_term_debt: number | null;
  cash: number | null;
  fcf: number | null;
  shares_diluted: number | null;
};

type MetricKind = "percent" | "multiple" | "money" | "shares";
type MetricItem = {
  key: string;
  title: string;
  kind: MetricKind;
  values: { fy: number; value: number }[];
};

// Standard look-back for every chart in this panel. Filers with less history
// simply show fewer bars; we never display more than the last 5 fiscal years.
const HISTORY_WINDOW = 5;

const GRID = "rgba(255,255,255,0.06)";
const AXIS = "rgba(255,255,255,0.4)";
const BAR_COLOR = "rgba(255,255,255,0.45)";
const LINE_COLOR = "#60a5fa";
const ROIC_TAX_RATE = 0.21;

const DEFAULT_METRICS = [
  "pe",
  "pb",
  "p_fcf",
  "fcf_yield",
  "roe",
  "roa",
  "roic",
  "revenue",
  "net_margin",
  "net_debt",
  "fcf",
  "shares_outstanding",
];

function emptyTrend(label: string): Trend {
  return { label, values: [], mean: null };
}

export function HistoricalRatiosPanel({
  ticker,
  quality,
  annual,
}: {
  ticker: string;
  quality: any;
  annual: AnnualRow[];
}) {
  const historyYears = HISTORY_WINDOW;
  const [selected, setSelected] = useState<string[]>(DEFAULT_METRICS);

  const [overlay, setOverlay] = useState(true);
  const [priceByYear, setPriceByYear] = useState<Record<number, number> | null>(null);

  useEffect(() => {
    let cancelled = false;
    if (!overlay) return;
    getPrices(ticker, "max")
      .then((r) => {
        if (cancelled) return;
        const byYear: Record<number, number> = {};
        for (const row of r.series || []) {
          const y = Number(String(row.date).slice(0, 4));
          if (!Number.isFinite(y) || typeof row.close !== "number") continue;
          byYear[y] = row.close;
        }
        setPriceByYear(byYear);
      })
      .catch(() => {
        if (!cancelled) setPriceByYear({});
      });
    return () => {
      cancelled = true;
    };
  }, [ticker, overlay]);

  const metrics = useMemo<MetricItem[]>(() => {
    const trimmedAnnual = [...(annual || [])]
      .filter((r) => Number.isFinite(r?.fy))
      .sort((a, b) => a.fy - b.fy)
      .slice(-historyYears);

    const fromTrend = (key: string, title: string, kind: MetricKind, t: Trend | undefined): MetricItem => ({
      key,
      title,
      kind,
      values: (t?.values || [])
        .filter((x) => Number.isFinite(x?.fy) && Number.isFinite(x?.value))
        .map((x) => ({ fy: Number(x.fy), value: Number(x.value) }))
        .sort((a, b) => a.fy - b.fy)
        .slice(-historyYears),
    });

    const pe = fromTrend("pe", "P/E", "multiple", quality?.pe_trend || emptyTrend("P/E"));
    const pb = fromTrend("pb", "P/B", "multiple", quality?.pb_trend || emptyTrend("P/B"));
    const pFcf = fromTrend("p_fcf", "P/FCF", "multiple", quality?.p_fcf_trend || emptyTrend("P/FCF"));
    const fcfYield = fromTrend(
      "fcf_yield",
      "FCF Yield",
      "percent",
      quality?.fcf_yield_trend || emptyTrend("FCF Yield"),
    );

    const byAnnual = (
      key: string,
      title: string,
      kind: MetricKind,
      fn: (r: AnnualRow) => number | null,
    ): MetricItem => ({
      key,
      title,
      kind,
      values: trimmedAnnual
        .map((r) => ({ fy: r.fy, value: fn(r) }))
        .filter((x): x is { fy: number; value: number } => Number.isFinite(x.value)),
    });

    const roe = byAnnual("roe", "ROE", "percent", (r) =>
      r.net_income != null && r.equity != null && r.equity !== 0 ? r.net_income / r.equity : null,
    );
    const roa = byAnnual("roa", "ROA", "percent", (r) =>
      r.net_income != null && r.assets != null && r.assets !== 0 ? r.net_income / r.assets : null,
    );
    const roic = byAnnual("roic", "ROIC", "percent", (r) => {
      if (r.operating_income == null || r.equity == null) return null;
      const debt = (r.short_term_debt || 0) + (r.long_term_debt || 0);
      const invested = r.equity + debt;
      if (!invested) return null;
      return (r.operating_income * (1 - ROIC_TAX_RATE)) / invested;
    });
    const revenue = byAnnual("revenue", "Revenue", "money", (r) => r.revenue ?? null);
    const netMargin = byAnnual("net_margin", "Net Margin", "percent", (r) =>
      r.net_income != null && r.revenue != null && r.revenue !== 0 ? r.net_income / r.revenue : null,
    );
    const netDebt = byAnnual("net_debt", "Net Debt", "money", (r) => {
      const debt = (r.short_term_debt || 0) + (r.long_term_debt || 0);
      const cash = r.cash || 0;
      return debt - cash;
    });
    const fcf = byAnnual("fcf", "Free Cash Flow", "money", (r) => r.fcf ?? null);
    const sharesOutstanding = byAnnual(
      "shares_outstanding",
      "Shares Outstanding",
      "shares",
      (r) => r.shares_diluted ?? null,
    );

    return [
      pe,
      pb,
      pFcf,
      fcfYield,
      roe,
      roa,
      roic,
      revenue,
      netMargin,
      netDebt,
      fcf,
      sharesOutstanding,
    ];
  }, [annual, historyYears, quality]);

  const activeMetrics = useMemo(() => {
    const selectedSet = new Set(selected);
    return metrics.filter((m) => selectedSet.has(m.key));
  }, [metrics, selected]);

  const toggleMetric = (key: string) => {
    setSelected((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
  };

  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev)]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] px-3 py-2">
        <div className="mono text-[10px] uppercase tracking-[0.14em] text-[var(--text-fade)]">
          Historical Ratios ({historyYears}y)
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setSelected(metrics.map((m) => m.key))}
            className="rounded-full border border-[var(--border)] px-2 py-1 text-[10px] uppercase tracking-[0.12em] text-[var(--text-dim)] hover:text-white"
          >
            All
          </button>
          <button
            type="button"
            onClick={() => setSelected([])}
            className="rounded-full border border-[var(--border)] px-2 py-1 text-[10px] uppercase tracking-[0.12em] text-[var(--text-dim)] hover:text-white"
          >
            Clear
          </button>
          <button
            type="button"
            role="switch"
            aria-checked={overlay}
            onClick={() => setOverlay((v) => !v)}
            className={`rounded-full border px-2 py-1 text-[10px] uppercase tracking-[0.12em] ${
              overlay
                ? "border-[#60a5fa]/70 bg-[#60a5fa]/10 text-[#60a5fa]"
                : "border-[var(--border)] text-[var(--text-dim)]"
            }`}
          >
            Price overlay
          </button>
        </div>
      </div>

      <div className="border-b border-[var(--border)] px-3 py-2">
        <div className="flex flex-wrap gap-1.5">
          {metrics.map((m) => {
            const active = selected.includes(m.key);
            return (
              <button
                key={m.key}
                type="button"
                onClick={() => toggleMetric(m.key)}
                className={`rounded-full border px-2.5 py-1 text-[11px] ${
                  active
                    ? "border-brand-500/70 bg-brand-500/10 text-brand-200"
                    : "border-[var(--border)] text-[var(--text-dim)] hover:text-white"
                }`}
              >
                {m.title}
              </button>
            );
          })}
        </div>
      </div>

      {activeMetrics.length === 0 ? (
        <div className="px-3 py-6 text-center text-sm text-[var(--text-dim)]">
          Select one or more metrics to display.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 p-3 md:grid-cols-2 xl:grid-cols-3">
          {activeMetrics.map((m) => (
            <TrendCard
              key={m.key}
              title={m.title}
              values={m.values}
              kind={m.kind}
              priceByYear={overlay ? priceByYear : null}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function TrendCard({
  title,
  values,
  kind,
  priceByYear,
}: {
  title: string;
  values: { fy: number; value: number }[];
  kind: MetricKind;
  priceByYear?: Record<number, number> | null;
}) {
  const data = useMemo(() => {
    const vals = values || [];
    if (!priceByYear) return vals;
    return vals.map((v) => ({
      ...v,
      price: typeof priceByYear[v.fy] === "number" ? priceByYear[v.fy] : null,
    }));
  }, [values, priceByYear]);

  return (
    <div className="overflow-hidden rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)]">
      <div className="mono border-b border-[var(--border)] px-2.5 py-1.5 text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)]">
        {title}
      </div>
      <div className="h-40 p-2">
        {data.length === 0 ? (
          <div className="grid h-full place-items-center text-[11px] text-[var(--text-fade)]">No data</div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis
                dataKey="fy"
                tick={{ fill: AXIS, fontSize: 10 }}
                tickLine={false}
                axisLine={false}
              />
              <YAxis
                yAxisId="left"
                tick={{ fill: AXIS, fontSize: 10 }}
                tickLine={false}
                axisLine={false}
                width={48}
                tickFormatter={(v) =>
                  kind === "percent"
                    ? `${(Number(v) * 100).toFixed(0)}%`
                    : kind === "money"
                      ? fmtMoney(Number(v))
                      : kind === "shares"
                        ? fmtShares(Number(v))
                        : Number(v).toFixed(1)
                }
              />
              {priceByYear && (
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  tick={{ fill: LINE_COLOR, fontSize: 10 }}
                  tickLine={false}
                  axisLine={false}
                  width={42}
                  tickFormatter={(v) => fmtMoney(v)}
                />
              )}
              <Tooltip
                contentStyle={{
                  background: "rgba(10,10,10,0.95)",
                  border: "1px solid rgba(255,255,255,0.16)",
                  borderRadius: 8,
                  fontSize: 12,
                }}
                labelStyle={{ color: "rgba(255,255,255,0.7)" }}
                formatter={(v: any, name: any) => {
                  if (name === "price") return [fmtMoney(Number(v)), "Price"];
                  return [
                    kind === "percent"
                      ? fmtPercent(Number(v))
                      : kind === "money"
                        ? fmtMoney(Number(v))
                        : kind === "shares"
                          ? fmtShares(Number(v))
                          : `${Number(v).toFixed(2)}x`,
                    title,
                  ];
                }}
              />
              <Bar yAxisId="left" dataKey="value" fill={BAR_COLOR} radius={[2, 2, 0, 0]} />
              {priceByYear && (
                <Line
                  yAxisId="right"
                  dataKey="price"
                  type="monotone"
                  stroke={LINE_COLOR}
                  strokeWidth={1.6}
                  dot={{ r: 2, fill: LINE_COLOR }}
                  connectNulls
                />
              )}
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
