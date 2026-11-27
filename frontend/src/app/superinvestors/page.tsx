"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import { useSearchParams, useRouter, usePathname } from "next/navigation";
import {
  listSuperinvestors,
  getSuperinvestor,
  refreshSuperinvestors,
  runScreener,
  type SuperinvestorSummary,
  type SuperinvestorPortfolio,
} from "@/lib/api";
import { DEMO_DISABLED_MSG, IS_DEMO } from "@/lib/demo";
import { fmtMoneyBillionsOrMillions, fmtPercent, fmtDate, fmtShares } from "@/lib/format";
import { ScreenerResultFilters } from "@/components/ScreenerResultFilters";
import {
  applyResultFilters,
  useSuperinvestorResultFilters,
} from "@/lib/screenerResultFilters";

export default function SuperinvestorsPage() {
  return (
    <Suspense
      fallback={<div className="py-12 text-center text-[var(--text-dim)]">Loading…</div>}
    >
      <SuperinvestorsView />
    </Suspense>
  );
}

function SuperinvestorsView() {
  const sp = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const selected = (sp.get("investor") || "").trim();

  const [investors, setInvestors] = useState<SuperinvestorSummary[]>([]);
  const [portfolio, setPortfolio] = useState<SuperinvestorPortfolio | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingPortfolio, setLoadingPortfolio] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshedAt, setRefreshedAt] = useState<number | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    let cancelled = false;
    listSuperinvestors()
      .then((res) => {
        if (cancelled) return;
        setInvestors(res.investors);
        setRefreshedAt(res.refreshed_at);
        setLoadingList(false);
      })
      .catch(() => {
        if (cancelled) return;
        setInvestors([]);
        setLoadingList(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const activeSlug = useMemo(() => {
    if (selected) return selected;
    return investors[0]?.slug ?? "";
  }, [selected, investors]);

  useEffect(() => {
    if (!activeSlug) return;
    let cancelled = false;
    setLoadingPortfolio(true);
    setError(null);
    getSuperinvestor(activeSlug)
      .then((p) => {
        if (cancelled) return;
        setPortfolio(p);
        setLoadingPortfolio(false);
      })
      .catch((e) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : "Failed to load portfolio");
        setPortfolio(null);
        setLoadingPortfolio(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeSlug]);

  // Fundamentals for the held tickers (from the local DB-backed screener), so
  // holdings can be filtered by P/E, ROIC, etc. — the same refine filters as
  // the screener results table.
  const [fundamentals, setFundamentals] = useState<Record<string, any>>({});
  const holdingTickers = useMemo(
    () =>
      Array.from(
        new Set(
          (portfolio?.holdings ?? [])
            .map((h) => (h.ticker || "").toUpperCase().trim())
            .filter(Boolean),
        ),
      ),
    [portfolio?.holdings],
  );
  const holdingTickersKey = holdingTickers.join(",");

  useEffect(() => {
    if (holdingTickers.length === 0) {
      setFundamentals({});
      return;
    }
    let cancelled = false;
    const ac = new AbortController();
    runScreener({ country: "sec", tickers: holdingTickersKey, limit: 12000 }, { signal: ac.signal })
      .then((res: any) => {
        if (cancelled) return;
        const map: Record<string, any> = {};
        for (const row of res.results || []) {
          const t = String(row.ticker || "").toUpperCase();
          if (t) map[t] = row;
        }
        setFundamentals(map);
      })
      .catch(() => {
        if (!cancelled) setFundamentals({});
      });
    return () => {
      cancelled = true;
      ac.abort();
    };
  }, [holdingTickersKey, holdingTickers.length]);

  const rules = useSuperinvestorResultFilters((s) => s.rules);
  // Merge each holding with its fundamentals row, then apply the refine rules.
  const enrichedHoldings = useMemo(() => {
    const holdings = portfolio?.holdings ?? [];
    return holdings.map((h) => {
      const t = (h.ticker || "").toUpperCase().trim();
      const fund = t ? fundamentals[t] : undefined;
      return { ...(fund || {}), ...h, ticker: h.ticker };
    });
  }, [portfolio?.holdings, fundamentals]);
  const filteredHoldings = useMemo(
    () => applyResultFilters(enrichedHoldings as Record<string, unknown>[], rules) as typeof enrichedHoldings,
    [enrichedHoldings, rules],
  );

  function select(slug: string) {
    const q = new URLSearchParams(Array.from(sp.entries()));
    q.set("investor", slug);
    router.push(`${pathname}?${q.toString()}`);
  }

  async function refresh() {
    if (refreshing) return;
    setRefreshing(true);
    setError(null);
    try {
      const res = await refreshSuperinvestors();
      setRefreshedAt(res.refreshed_at);
      // Re-pull the visible portfolio so the new holdings show immediately.
      if (activeSlug) {
        setLoadingPortfolio(true);
        const p = await getSuperinvestor(activeSlug);
        setPortfolio(p);
        setLoadingPortfolio(false);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Refresh failed");
    } finally {
      setRefreshing(false);
    }
  }

  return (
    <div className="space-y-8 animate-rise">
      <div>
        <h1 className="display text-4xl leading-[1.05] tracking-tight-2 md:text-5xl">
          Superinvestor portfolios
        </h1>
        <div className="hairline mt-8" />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-xs text-[var(--text-dim)]">
          {refreshedAt ? (
            <>
              Updated{" "}
              <span className="text-white">
                {new Date(refreshedAt).toLocaleString(undefined, {
                  month: "short",
                  day: "numeric",
                  hour: "numeric",
                  minute: "2-digit",
                })}
              </span>
            </>
          ) : (
            <span className="text-[var(--text-fade)]">Not refreshed yet</span>
          )}
        </div>
        <button
          type="button"
          onClick={refresh}
          disabled={refreshing || IS_DEMO}
          title={IS_DEMO ? DEMO_DISABLED_MSG : "Re-pull every investor's latest 13F filing from SEC EDGAR"}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3.5 py-2 text-sm font-medium text-[var(--text-dim)] transition-colors hover:border-[var(--border-strong)] hover:text-white disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
          {refreshing ? "Refreshing…" : "Refresh portfolios"}
        </button>
      </div>

      <div className="flex flex-wrap gap-2">
        {loadingList && investors.length === 0
          ? Array.from({ length: 6 }).map((_, i) => (
              <div
                key={i}
                className="h-9 w-40 animate-pulse rounded-full border border-[var(--border)] bg-[var(--bg-elev-2)]"
              />
            ))
          : investors.map((inv) => {
              const active = inv.slug === activeSlug;
              return (
                <button
                  key={inv.slug}
                  onClick={() => select(inv.slug)}
                  title={inv.blurb}
                  className={`rounded-full border px-3.5 py-1.5 text-sm transition-colors ${
                    active
                      ? "border-brand-500 bg-brand-500/10 text-brand-200"
                      : "border-[var(--border)] bg-[var(--bg-elev)] text-[var(--text-dim)] hover:text-white"
                  }`}
                >
                  <span className="font-medium text-white/90">{inv.name}</span>
                  <span className="ml-2 text-xs text-[var(--text-fade)]">{inv.manager}</span>
                </button>
              );
            })}
      </div>

      {portfolio && (
        <div className="card overflow-hidden">
          <div className="card-head flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-col">
              <span className="text-base font-medium text-white">{portfolio.name}</span>
              <span className="text-xs text-[var(--text-dim)]">{portfolio.manager}</span>
            </div>
            <div className="flex flex-wrap items-center gap-4 text-xs text-[var(--text-fade)]">
              {portfolio.period && (
                <span>
                  As of <span className="text-[var(--text-dim)]">{portfolio.period}</span>
                </span>
              )}
              {portfolio.filed && (
                <span>
                  Filed <span className="text-[var(--text-dim)]">{fmtDate(portfolio.filed)}</span>
                </span>
              )}
              {typeof portfolio.total_value === "number" && (
                <span>
                  Value{" "}
                  <span className="text-[var(--text-dim)]">
                    {fmtMoneyBillionsOrMillions(portfolio.total_value, 1)}
                  </span>
                </span>
              )}
              {typeof portfolio.holding_count === "number" && (
                <span>
                  <span className="text-[var(--text-dim)]">{portfolio.holding_count}</span> holdings
                </span>
              )}
            </div>
          </div>

          {portfolio.holdings.length > 0 && (
            <ScreenerResultFilters
              useStore={useSuperinvestorResultFilters}
              totalRows={portfolio.holdings.length}
              filteredRows={filteredHoldings.length}
            />
          )}

          {loadingPortfolio ? (
            <div className="px-4 py-12 text-center text-[var(--text-dim)]">Loading holdings…</div>
          ) : error ? (
            <div className="px-4 py-12 text-center text-red-400">{error}</div>
          ) : portfolio.holdings.length === 0 ? (
            <div className="px-4 py-12 text-center text-[var(--text-dim)]">
              {portfolio.error || "No holdings reported."}
            </div>
          ) : filteredHoldings.length === 0 ? (
            <div className="px-4 py-12 text-center text-[var(--text-dim)]">
              No holdings match your filters. Loosen or remove a rule. (Holdings with no local
              fundamentals data are excluded when a metric filter is active.)
            </div>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--text-dim)]">
                  <Th>#</Th>
                  <Th>Holding</Th>
                  <Th>Ticker</Th>
                  <Th align="right">Weight</Th>
                  <Th align="right">Market value</Th>
                  <Th align="right">Shares</Th>
                </tr>
              </thead>
              <tbody>
                {filteredHoldings.map((h, i) => (
                  <tr
                    key={`${h.cusip ?? h.name}-${i}`}
                    className="border-b border-[var(--border)] hover:bg-[var(--bg-elev-2)]/60"
                  >
                    <Td className="text-[var(--text-fade)]">{i + 1}</Td>
                    <Td>
                      <span className="text-white">{h.name}</span>
                    </Td>
                    <Td>
                      {h.ticker ? (
                        <Link
                          href={`/stock/${h.ticker}`}
                          className="font-mono font-semibold text-brand-200 hover:underline"
                        >
                          {h.ticker}
                        </Link>
                      ) : (
                        <span className="text-[var(--text-fade)]">—</span>
                      )}
                    </Td>
                    <Td align="right">
                      <div className="flex items-center justify-end gap-2">
                        <div className="hidden h-1.5 w-24 overflow-hidden rounded-full bg-[var(--bg-elev-2)] sm:block">
                          <div
                            className="h-full rounded-full bg-brand-500/70"
                            style={{ width: `${Math.min(100, h.weight * 100)}%` }}
                          />
                        </div>
                        <span className="tnum w-12 text-right text-white">
                          {fmtPercent(h.weight, 1)}
                        </span>
                      </div>
                    </Td>
                    <Td align="right" className="tnum text-[var(--text-dim)]">
                      {fmtMoneyBillionsOrMillions(h.value, 1)}
                    </Td>
                    <Td align="right" className="tnum text-[var(--text-dim)]">
                      {fmtShares(h.shares)}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <div className="border-t border-[var(--border)] px-4 py-2.5 text-[11px] text-[var(--text-fade)]">
            Source: SEC EDGAR Form 13F-HR. 13F covers US-listed long positions only; foreign and
            short positions are not disclosed.
          </div>
        </div>
      )}
    </div>
  );
}

function Th({
  children,
  align,
}: {
  children?: React.ReactNode;
  align?: "left" | "right";
}) {
  return (
    <th
      className={`px-3 py-2 ${align === "right" ? "text-right" : "text-left"} text-[11px] uppercase tracking-widest`}
    >
      {children}
    </th>
  );
}

function Td({
  children,
  align,
  className = "",
}: {
  children: React.ReactNode;
  align?: "left" | "right";
  className?: string;
}) {
  return (
    <td
      className={`px-3 py-2.5 ${align === "right" ? "text-right" : "text-left"} ${className}`}
    >
      {children}
    </td>
  );
}
