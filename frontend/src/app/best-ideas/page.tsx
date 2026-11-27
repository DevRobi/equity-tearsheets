"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { RefreshCw, Search } from "lucide-react";
import {
  getBestIdeas,
  refreshBestIdeas,
  type BestIdeas,
  type BestIdeasManager,
  type BestIdeasPosition,
} from "@/lib/api";
import { DEMO_DISABLED_MSG, IS_DEMO } from "@/lib/demo";
import { fmtMoneyBillionsOrMillions, fmtPercent, fmtDate } from "@/lib/format";

type View = "positions" | "stocks" | "moves";
type MoveKind = "ALL" | "NEW" | "ADD";

const VIEWS: { key: View; label: string; hint: string }[] = [
  { key: "positions", label: "Top positions", hint: "Every manager's holdings, pooled and ranked by % of that manager's portfolio" },
  { key: "stocks", label: "By stock", hint: "Positions grouped by stock: how many of these managers own it and how big" },
  { key: "moves", label: "New & added", hint: "NEW and ADD positions in the latest 13F versus the quarter before" },
];
const MIN_ADD = [
  { label: "Any add", value: 0 },
  { label: "+10%", value: 0.1 },
  { label: "+25%", value: 0.25 },
  { label: "+50%", value: 0.5 },
];

export default function BestIdeasPage() {
  const [data, setData] = useState<BestIdeas | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<View>("positions");
  const [excluded, setExcluded] = useState<Set<string>>(new Set());
  const [query, setQuery] = useState("");
  const [moveKind, setMoveKind] = useState<MoveKind>("ALL");
  const [minAdd, setMinAdd] = useState(0);
  const [limit, setLimit] = useState(100);

  useEffect(() => {
    let cancelled = false;
    getBestIdeas()
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, []);

  async function refresh() {
    if (refreshing) return;
    setRefreshing(true);
    setError(null);
    try {
      setData(await refreshBestIdeas());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Refresh failed");
    } finally {
      setRefreshing(false);
    }
  }

  const managers = data?.managers ?? [];
  const withData = managers.filter((m) => m.position_count > 0);
  const without = managers.filter((m) => m.position_count === 0);
  const latestPeriod = useMemo(
    () => withData.map((m) => m.period || "").sort().at(-1) || null,
    [withData],
  );

  const q = query.trim().toLowerCase();
  const matches = (p: { ticker: string | null; name: string }) =>
    !q || (p.ticker || "").toLowerCase().includes(q) || p.name.toLowerCase().includes(q);
  const included = (slug: string) => !excluded.has(slug);

  const positions = useMemo(
    () => (data?.positions ?? []).filter((p) => included(p.manager) && matches(p)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [data, excluded, q],
  );
  const moves = useMemo(
    () =>
      (data?.moves ?? []).filter(
        (p) =>
          included(p.manager) &&
          matches(p) &&
          (moveKind === "ALL" || p.status === moveKind) &&
          (p.status === "NEW" || minAdd === 0 || (p.share_change ?? 0) >= minAdd),
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [data, excluded, q, moveKind, minAdd],
  );
  const stocks = useMemo(() => {
    // Recompute from the filtered positions so excluding a manager re-ranks the list.
    const map = new Map<string, { ticker: string | null; name: string; holders: BestIdeasPosition[]; total: number; max: number }>();
    for (const p of positions) {
      const key = p.issuer || p.ticker || p.name; // CUSIP issuer code merges BRK.A/BRK.B, GOOG/GOOGL
      const s = map.get(key) ?? { ticker: p.ticker, name: p.name, holders: [], total: 0, max: 0 };
      s.holders.push(p);
      s.total += p.weight;
      s.max = Math.max(s.max, p.weight);
      map.set(key, s);
    }
    return Array.from(map.values()).sort((a, b) => b.total - a.total || b.max - a.max);
  }, [positions]);

  const rowCount = view === "positions" ? positions.length : view === "stocks" ? stocks.length : moves.length;

  function toggle(slug: string) {
    setExcluded((prev) => {
      const next = new Set(prev);
      next.has(slug) ? next.delete(slug) : next.add(slug);
      return next;
    });
  }

  return (
    <div className="space-y-8 animate-rise">
      <div>
        <h1 className="display text-4xl leading-[1.05] tracking-tight-2 md:text-5xl">Superinvestor best ideas</h1>
        <p className="mt-4 max-w-3xl text-[15px] text-[var(--text-dim)]">
          The highest-conviction bets of {withData.length || "the"} managers, pooled from their latest 13F filings
          and ranked by how much of each portfolio a position takes up. A 30% position is a bigger statement than
          a 1% one, whoever holds it.
        </p>
        <div className="hairline mt-8" />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-xs text-[var(--text-dim)]">
          {latestPeriod && (
            <>
              Latest quarter <span className="text-white">{quarterLabel(latestPeriod)}</span>
              <span className="mx-2 text-[var(--text-fade)]">·</span>
            </>
          )}
          {data?.refreshed_at ? (
            <>
              Checked EDGAR{" "}
              <span className="text-white">
                {new Date(data.refreshed_at).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}
              </span>
            </>
          ) : (
            <span className="text-[var(--text-fade)]">Cached filings</span>
          )}
        </div>
        <button
          type="button"
          onClick={refresh}
          disabled={refreshing || IS_DEMO}
          title={IS_DEMO ? DEMO_DISABLED_MSG : "Check SEC EDGAR for newer 13F filings and rebuild every portfolio"}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3.5 py-2 text-sm font-medium text-[var(--text-dim)] transition-colors hover:border-[var(--border-strong)] hover:text-white disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
          {refreshing ? "Checking filings…" : "Refresh 13Fs"}
        </button>
      </div>

      {/* managers: click to include / exclude */}
      <div className="space-y-2">
        <div className="text-[11px] uppercase tracking-widest text-[var(--text-fade)]">Managers · click to include or exclude</div>
        <div className="flex flex-wrap gap-2">
          {loading && managers.length === 0
            ? Array.from({ length: 8 }).map((_, i) => (
                <div key={i} className="h-12 w-44 animate-pulse rounded-xl border border-[var(--border)] bg-[var(--bg-elev-2)]" />
              ))
            : withData.map((m) => <ManagerChip key={m.slug} m={m} on={included(m.slug)} onClick={() => toggle(m.slug)} />)}
        </div>
      </div>

      {error && <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}

      <div className="card overflow-hidden">
        <div className="card-head flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1 rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] p-1">
            {VIEWS.map((v) => (
              <button
                key={v.key}
                title={v.hint}
                onClick={() => {
                  setView(v.key);
                  setLimit(100);
                }}
                className={`rounded-md px-3 py-1.5 text-sm transition-colors ${
                  view === v.key ? "bg-brand-500/15 text-white" : "text-[var(--text-dim)] hover:text-white"
                }`}
              >
                {v.label}
                <span className="ml-1.5 text-xs text-[var(--text-fade)]">
                  {v.key === "positions" ? positions.length : v.key === "stocks" ? stocks.length : moves.length}
                </span>
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {view === "moves" && (
              <>
                <Segmented
                  options={[{ label: "New + add", value: "ALL" }, { label: "New", value: "NEW" }, { label: "Add", value: "ADD" }]}
                  value={moveKind}
                  onChange={(v) => setMoveKind(v as MoveKind)}
                />
                <Segmented
                  options={MIN_ADD.map((o) => ({ label: o.label, value: String(o.value) }))}
                  value={String(minAdd)}
                  onChange={(v) => setMinAdd(Number(v))}
                  title="Minimum increase in shares for an ADD"
                />
              </>
            )}
            <label className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-fade)]" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter ticker or name"
                className="w-48 rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] py-1.5 pl-8 pr-3 text-sm text-white placeholder:text-[var(--text-fade)] focus:border-[var(--border-strong)] focus:outline-none"
              />
            </label>
          </div>
        </div>

        <div className="border-b border-[var(--border)] px-4 py-2 text-xs text-[var(--text-dim)]">
          {VIEWS.find((v) => v.key === view)?.hint}.
        </div>

        {loading ? (
          <div className="px-4 py-12 text-center text-[var(--text-dim)]">Reading 13F filings…</div>
        ) : rowCount === 0 ? (
          <div className="px-4 py-12 text-center text-[var(--text-dim)]">Nothing matches.</div>
        ) : (
          <div className="overflow-x-auto">
            {view === "positions" && <PositionsTable rows={positions.slice(0, limit)} />}
            {view === "stocks" && <StocksTable rows={stocks.slice(0, limit)} />}
            {view === "moves" && <MovesTable rows={moves.slice(0, limit)} />}
          </div>
        )}
        {rowCount > limit && (
          <button
            onClick={() => setLimit((l) => l + 200)}
            className="w-full border-t border-[var(--border)] px-4 py-2.5 text-sm text-[var(--text-dim)] hover:bg-[var(--bg-elev-2)] hover:text-white"
          >
            Show more ({rowCount - limit} left)
          </button>
        )}
        <div className="border-t border-[var(--border)] px-4 py-2.5 text-[11px] leading-relaxed text-[var(--text-fade)]">
          Source: SEC EDGAR Form 13F-HR, latest quarter versus the one before. Weights use long stock and bond lines
          only; put and call options are left out because a 13F reports their underlying notional. A 13F shows
          US-listed long positions only and is filed up to 45 days after quarter end. Share classes of the same
          company (e.g. GOOG and GOOGL) are merged.
        </div>
      </div>

      {without.length > 0 && (
        <div className="card overflow-hidden">
          <div className="card-head text-sm font-medium text-white">Not in the 13F data</div>
          <ul className="divide-y divide-[var(--border)]">
            {without.map((m) => (
              <li key={m.slug} className="flex flex-wrap items-baseline justify-between gap-2 px-4 py-2.5 text-sm">
                <span>
                  <span className="text-white">{m.person}</span>
                  {m.firm && <span className="ml-2 text-xs text-[var(--text-fade)]">{m.firm}</span>}
                </span>
                <span className="text-xs text-[var(--text-dim)]">{m.error || m.note}</span>
              </li>
            ))}
          </ul>
          <div className="border-t border-[var(--border)] px-4 py-2.5 text-[11px] text-[var(--text-fade)]">
            To pool their ideas with the rest, add holdings from letters or posts to{" "}
            <code className="text-[var(--text-dim)]">backend/data/best_ideas_manual.json</code> (ticker, % weight,
            optional NEW or ADD).
          </div>
        </div>
      )}
    </div>
  );
}

function quarterLabel(period: string) {
  const d = new Date(period + "T00:00:00");
  return `Q${Math.floor(d.getMonth() / 3) + 1} ${d.getFullYear()}`;
}

function ManagerChip({ m, on, onClick }: { m: BestIdeasManager; on: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      title={[m.firm, m.note, m.period ? `13F as of ${m.period}, filed ${fmtDate(m.filed)}` : ""].filter(Boolean).join("\n")}
      className={`flex flex-col items-start rounded-xl border px-3 py-1.5 text-left transition-colors ${
        on
          ? "border-brand-500/60 bg-brand-500/10"
          : "border-[var(--border)] bg-[var(--bg-elev)] opacity-50 hover:opacity-80"
      }`}
    >
      <span className="text-sm font-medium text-white">{m.person}</span>
      <span className="text-[11px] text-[var(--text-dim)]">
        {m.position_count} positions
        {typeof m.total_value === "number" && <> · {fmtMoneyBillionsOrMillions(m.total_value, 1)}</>}
        {m.source === "manual" && <> · manual</>}
      </span>
    </button>
  );
}

function Segmented({
  options,
  value,
  onChange,
  title,
}: {
  options: { label: string; value: string }[];
  value: string;
  onChange: (v: string) => void;
  title?: string;
}) {
  return (
    <div title={title} className="flex rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => onChange(o.value)}
          className={`rounded-md px-2.5 py-1 text-xs transition-colors ${
            value === o.value ? "bg-brand-500/15 text-white" : "text-[var(--text-dim)] hover:text-white"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function Stock({ ticker, name }: { ticker: string | null; name: string }) {
  return (
    <div className="flex items-baseline gap-2">
      {ticker ? (
        <Link href={`/stock/${ticker}`} className="font-mono text-[13px] font-semibold text-brand-200 hover:underline">
          {ticker}
        </Link>
      ) : (
        <span className="font-mono text-[13px] text-[var(--text-fade)]">n/a</span>
      )}
      <span className="truncate text-white/90">{titleCase(name)}</span>
    </div>
  );
}

function titleCase(s: string) {
  if (s !== s.toUpperCase()) return s;
  return s.toLowerCase().replace(/\b([a-z])/g, (c) => c.toUpperCase());
}

function WeightBar({ w }: { w: number }) {
  return (
    <div className="flex items-center justify-end gap-2">
      <div className="hidden h-1.5 w-24 overflow-hidden rounded-full bg-[var(--bg-elev-2)] sm:block">
        <div className="h-full rounded-full bg-brand-500/70" style={{ width: `${Math.min(100, w * 100 * 2)}%` }} />
      </div>
      <span className="tnum w-14 text-right font-medium text-white">{fmtPercent(w, 1)}</span>
    </div>
  );
}

function StatusBadge({ status, change }: { status: BestIdeasPosition["status"]; change: number | null }) {
  if (!status) return <span className="text-[var(--text-fade)]">n/a</span>;
  const tone =
    status === "NEW"
      ? "border-emerald-400/50 bg-emerald-400/10 text-emerald-300"
      : status === "ADD"
        ? "border-sky-400/50 bg-sky-400/10 text-sky-300"
        : status === "TRIM"
          ? "border-amber-400/40 bg-amber-400/10 text-amber-300"
          : "border-[var(--border)] text-[var(--text-dim)]";
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold tracking-wider ${tone}`}>{status}</span>
      {change !== null && status !== "HOLD" && (
        <span className="tnum text-xs text-[var(--text-dim)]">
          {change > 0 ? "+" : ""}
          {(change * 100).toFixed(0)}%
        </span>
      )}
    </span>
  );
}

function PositionsTable({ rows }: { rows: BestIdeasPosition[] }) {
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="border-b border-[var(--border)] text-[var(--text-dim)]">
          <Th>#</Th>
          <Th>Stock</Th>
          <Th>Manager</Th>
          <Th align="right">% of portfolio</Th>
          <Th align="right">Rank in book</Th>
          <Th align="right">Value</Th>
          <Th>Last quarter</Th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={`${r.manager}-${r.issuer}`} className="border-b border-[var(--border)] hover:bg-[var(--bg-elev-2)]/60">
            <Td className="tnum text-[var(--text-fade)]">{i + 1}</Td>
            <Td><Stock ticker={r.ticker} name={r.name} /></Td>
            <Td><span className="text-white/90">{r.person}</span></Td>
            <Td align="right"><WeightBar w={r.weight} /></Td>
            <Td align="right" className="tnum text-[var(--text-dim)]">#{r.rank}</Td>
            <Td align="right" className="tnum text-[var(--text-dim)]">{fmtMoneyBillionsOrMillions(r.value, 1)}</Td>
            <Td><StatusBadge status={r.status} change={r.share_change} /></Td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function StocksTable({
  rows,
}: {
  rows: { ticker: string | null; name: string; holders: BestIdeasPosition[]; total: number; max: number }[];
}) {
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="border-b border-[var(--border)] text-[var(--text-dim)]">
          <Th>#</Th>
          <Th>Stock</Th>
          <Th align="right">Holders</Th>
          <Th align="right">Combined weight</Th>
          <Th align="right">Largest</Th>
          <Th>Held by (% of their portfolio)</Th>
        </tr>
      </thead>
      <tbody>
        {rows.map((s, i) => (
          <tr key={`${s.ticker}-${s.name}`} className="border-b border-[var(--border)] align-top hover:bg-[var(--bg-elev-2)]/60">
            <Td className="tnum text-[var(--text-fade)]">{i + 1}</Td>
            <Td><Stock ticker={s.ticker} name={s.name} /></Td>
            <Td align="right" className="tnum text-white">{s.holders.length}</Td>
            <Td align="right"><WeightBar w={s.total} /></Td>
            <Td align="right" className="tnum text-[var(--text-dim)]">{fmtPercent(s.max, 1)}</Td>
            <Td>
              <div className="flex flex-wrap gap-1">
                {[...s.holders].sort((a, b) => b.weight - a.weight).map((h) => (
                  <span
                    key={h.manager}
                    className={`rounded-full border px-2 py-0.5 text-[11px] ${
                      h.status === "NEW" || h.status === "ADD"
                        ? "border-sky-400/40 text-sky-200"
                        : "border-[var(--border)] text-[var(--text-dim)]"
                    }`}
                    title={h.status ? `${h.status} last quarter` : undefined}
                  >
                    {h.person} {fmtPercent(h.weight, 1)}
                  </span>
                ))}
              </div>
            </Td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function MovesTable({ rows }: { rows: BestIdeasPosition[] }) {
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="border-b border-[var(--border)] text-[var(--text-dim)]">
          <Th>#</Th>
          <Th>Stock</Th>
          <Th>Manager</Th>
          <Th>Move</Th>
          <Th align="right">% of portfolio now</Th>
          <Th align="right">Quarter before</Th>
          <Th align="right">Value</Th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={`${r.manager}-${r.issuer}`} className="border-b border-[var(--border)] hover:bg-[var(--bg-elev-2)]/60">
            <Td className="tnum text-[var(--text-fade)]">{i + 1}</Td>
            <Td><Stock ticker={r.ticker} name={r.name} /></Td>
            <Td><span className="text-white/90">{r.person}</span></Td>
            <Td><StatusBadge status={r.status} change={r.share_change} /></Td>
            <Td align="right"><WeightBar w={r.weight} /></Td>
            <Td align="right" className="tnum text-[var(--text-dim)]">
              {r.prev_weight === null ? "new" : fmtPercent(r.prev_weight, 1)}
            </Td>
            <Td align="right" className="tnum text-[var(--text-dim)]">{fmtMoneyBillionsOrMillions(r.value, 1)}</Td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Th({ children, align }: { children?: React.ReactNode; align?: "left" | "right" }) {
  return (
    <th className={`whitespace-nowrap px-3 py-2 ${align === "right" ? "text-right" : "text-left"} text-[11px] uppercase tracking-widest`}>
      {children}
    </th>
  );
}

function Td({ children, align, className = "" }: { children: React.ReactNode; align?: "left" | "right"; className?: string }) {
  return <td className={`px-3 py-2.5 ${align === "right" ? "text-right" : "text-left"} ${className}`}>{children}</td>;
}
