"use client";

import { useMemo, useState } from "react";
import { fmtMoneyFull, fmtPercent } from "@/lib/format";

export type FootballRow = {
  id: string;
  label: string;
  group: "dcf" | "multiples" | "market";
  available: boolean;
  low?: number;
  mid?: number | null;
  high?: number;
  detail?: string;
  reason?: string;
  mid_vs_price?: number;
};

export type FootballFieldData = {
  price: number | null;
  currency?: string | null;
  rows: FootballRow[];
  reverse_dcf?: {
    implied_growth: number | null;
    note?: string | null;
    fcf_cagr_5y?: number | null;
    revenue_cagr_5y?: number | null;
  } | null;
  blocked?: boolean;
  blocked_reasons?: string[];
  method_note?: string;
};

// One hue per method family; identity is also carried by the row label.
const GROUP_FILL: Record<FootballRow["group"], string> = {
  dcf: "rgba(96,165,250,0.55)", // blue
  multiples: "rgba(167,139,250,0.55)", // violet
  market: "rgba(255,255,255,0.22)", // neutral: market context, not a valuation
};

function niceTicks(lo: number, hi: number, count = 5): number[] {
  const span = hi - lo;
  if (span <= 0) return [lo];
  const raw = span / count;
  const pow = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * pow).find((s) => span / s <= count) ?? raw;
  const out: number[] = [];
  for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) out.push(t);
  return out;
}

function fmtPx(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "—";
  return v >= 1000 ? `$${Math.round(v).toLocaleString()}` : fmtMoneyFull(v, v < 10 ? 2 : 0);
}

export function FootballField({ data }: { data: FootballFieldData | null | undefined }) {
  const [showAnyway, setShowAnyway] = useState(false);
  const [hover, setHover] = useState<string | null>(null);

  const rows = data?.rows ?? [];
  const avail = rows.filter((r) => r.available && r.low != null && r.high != null);
  const skipped = rows.filter((r) => !r.available);
  const price = data?.price ?? null;

  const domain = useMemo(() => {
    const xs = avail.flatMap((r) => [r.low as number, r.high as number]);
    if (price != null) xs.push(price);
    if (!xs.length) return null;
    let lo = Math.min(...xs);
    let hi = Math.max(...xs);
    const pad = (hi - lo) * 0.06 || hi * 0.1;
    lo = Math.max(0, lo - pad);
    hi = hi + pad;
    return { lo, hi };
  }, [avail, price]);

  if (!data) return null;
  const blocked = !!data.blocked && !showAnyway;
  const pos = (v: number) => (domain ? ((v - domain.lo) / (domain.hi - domain.lo)) * 100 : 0);
  const ticks = domain ? niceTicks(domain.lo, domain.hi) : [];
  const hovered = avail.find((r) => r.id === hover);
  const rdcf = data.reverse_dcf;

  return (
    <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-elev)]">
      <div className="mono flex items-center justify-between border-b border-[var(--border)] px-3 py-1.5 text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)]">
        <span>Valuation football field · implied value / share</span>
        {price != null ? (
          <span className="normal-case tracking-normal text-white">
            Price {fmtPx(price)}
            {data.currency ? ` ${data.currency}` : ""}
          </span>
        ) : null}
      </div>

      {blocked ? (
        <div className="space-y-2 px-3 py-3 text-[11px]">
          <div className="text-red-300">
            Hidden: the data-quality checks failed, so these ranges would be misleading.
          </div>
          <ul className="list-disc space-y-0.5 pl-4 text-[var(--text-dim)]">
            {(data.blocked_reasons ?? []).map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          <button
            type="button"
            onClick={() => setShowAnyway(true)}
            className="mono rounded border border-[var(--border)] px-2 py-0.5 text-[10px] uppercase tracking-[0.1em] text-[var(--text-dim)] hover:border-[var(--border-strong)]"
          >
            Show anyway
          </button>
        </div>
      ) : !domain || !avail.length ? (
        <div className="px-3 py-3 text-[11px] text-[var(--text-fade)]">
          Not enough data for any valuation method.
        </div>
      ) : (
        <div className="px-3 pb-3 pt-6">
          <div className="relative">
            {/* rows */}
            <div className="space-y-1.5">
              {avail.map((r) => {
                const l = pos(r.low as number);
                const w = Math.max(pos(r.high as number) - l, 0.6);
                return (
                  <div
                    key={r.id}
                    className="grid grid-cols-[minmax(0,9.5rem)_1fr] items-center gap-2 sm:grid-cols-[minmax(0,11rem)_1fr]"
                    onMouseEnter={() => setHover(r.id)}
                    onMouseLeave={() => setHover(null)}
                  >
                    <div className="truncate text-[10px] text-[var(--text-dim)]" title={r.label}>
                      {r.label}
                    </div>
                    <div className="relative h-6">
                      <div className="absolute inset-y-[11px] left-0 right-0 bg-[var(--border-faint)]" />
                      <div
                        className="absolute top-1 h-4 rounded-[4px] transition-opacity"
                        style={{
                          left: `${l}%`,
                          width: `${w}%`,
                          background: GROUP_FILL[r.group],
                          opacity: hover && hover !== r.id ? 0.45 : 1,
                        }}
                      />
                      {r.mid != null ? (
                        <div
                          className="absolute top-0.5 h-5 w-[2px] rounded bg-white"
                          style={{ left: `calc(${pos(r.mid)}% - 1px)` }}
                        />
                      ) : null}
                      <span
                        className="mono tnum absolute top-[5px] -translate-x-full pr-1 text-[9px] text-[var(--text-fade)]"
                        style={{ left: `${l}%` }}
                      >
                        {fmtPx(r.low)}
                      </span>
                      <span
                        className="mono tnum absolute top-[5px] pl-1 text-[9px] text-[var(--text-fade)]"
                        style={{ left: `${l + w}%` }}
                      >
                        {fmtPx(r.high)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* price line spans the plot column only */}
            {price != null ? (
              <div
                className="pointer-events-none absolute inset-y-0 left-[calc(9.5rem+0.5rem)] right-0 sm:left-[calc(11rem+0.5rem)]"
                aria-hidden
              >
                <div
                  className="absolute -bottom-1 top-0 w-[2px] -translate-x-1/2 bg-amber-300"
                  style={{ left: `${pos(price)}%` }}
                />
                <span
                  className="mono tnum absolute -top-4 -translate-x-1/2 whitespace-nowrap text-[9px] text-amber-200"
                  style={{ left: `${pos(price)}%` }}
                >
                  price {fmtPx(price)}
                </span>
              </div>
            ) : null}
          </div>

          {/* axis */}
          <div className="grid grid-cols-[minmax(0,9.5rem)_1fr] gap-2 sm:grid-cols-[minmax(0,11rem)_1fr]">
            <div />
            <div className="relative mt-1 h-4 border-t border-[var(--border)]">
              {ticks.map((t) => (
                <span
                  key={t}
                  className="mono tnum absolute top-0.5 -translate-x-1/2 text-[9px] text-[var(--text-fade)]"
                  style={{ left: `${pos(t)}%` }}
                >
                  {fmtPx(t)}
                </span>
              ))}
            </div>
          </div>

          {/* hover detail / legend */}
          <div className="mt-2 min-h-[2.25rem] text-[10px] leading-snug text-[var(--text-dim)]">
            {hovered ? (
              <>
                <span className="text-white">{hovered.label}</span>: {fmtPx(hovered.low)} – {fmtPx(hovered.high)}
                {hovered.mid != null ? (
                  <>
                    {" "}· marker {fmtPx(hovered.mid)} (
                    {hovered.mid_vs_price != null
                      ? `${hovered.mid_vs_price >= 0 ? "+" : ""}${(hovered.mid_vs_price * 100).toFixed(0)}% vs price`
                      : ""}
                    )
                  </>
                ) : null}
                <div className="text-[var(--text-fade)]">{hovered.detail}</div>
              </>
            ) : (
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[var(--text-fade)]">
                <LegendSwatch color={GROUP_FILL.dcf} label="DCF bear–bull (marker = base)" />
                <LegendSwatch color={GROUP_FILL.multiples} label="Own-history multiple p25–p75 (marker = median)" />
                <LegendSwatch color={GROUP_FILL.market} label="52-week range" />
                <span className="flex items-center gap-1">
                  <span className="inline-block h-3 w-[2px] bg-amber-300" /> current price
                </span>
              </div>
            )}
          </div>
        </div>
      )}

      <div className="space-y-1 border-t border-[var(--border-faint)] px-3 py-2 text-[10px] text-[var(--text-dim)]">
        {rdcf ? (
          <div>
            <span className="mono uppercase tracking-[0.1em] text-[var(--text-fade)]">Reverse DCF · </span>
            {rdcf.implied_growth != null ? (
              <>
                today&apos;s price implies{" "}
                <span className="text-white">{fmtPercent(rdcf.implied_growth)}</span> FCF growth/yr for 10
                years (10% discount, 2.5% terminal). History: FCF{" "}
                {fmtPercent(rdcf.fcf_cagr_5y ?? null)}, revenue {fmtPercent(rdcf.revenue_cagr_5y ?? null)} 5y CAGR.
              </>
            ) : (
              rdcf.note
            )}
          </div>
        ) : null}
        {skipped.length ? (
          <div className="text-[var(--text-fade)]">
            Not shown: {skipped.map((r) => `${r.label} (${r.reason})`).join(" · ")}
          </div>
        ) : null}
        <div className="text-[var(--text-fade)]">{data.method_note}</div>
      </div>
    </div>
  );
}

function LegendSwatch({ color, label }: { color: string; label: string }) {
  return (
    <span className="flex items-center gap-1">
      <span className="inline-block h-2.5 w-4 rounded-[3px]" style={{ background: color }} />
      {label}
    </span>
  );
}
