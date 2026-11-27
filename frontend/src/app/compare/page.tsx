"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowDown,
  ArrowUp,
  BarChart3,
  Bookmark,
  Check,
  ChevronDown,
  Columns3,
  Plus,
  Save,
  Search,
  Shuffle,
  SlidersHorizontal,
  Trash2,
  X,
} from "lucide-react";
import { getStock, search, type SearchResult, type StockDetail } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useSavedComparisons, type SavedComparison } from "@/lib/savedComparisons";
import {
  fmtDate,
  fmtMoney,
  fmtMoneyFull,
  fmtMultiple,
  fmtNumber,
  fmtPercent,
} from "@/lib/format";

type MetricKind =
  | "money"
  | "price"
  | "multiple"
  | "percent"
  | "percentPoints"
  | "integer"
  | "number"
  | "date"
  | "text";

type MetricDef = {
  path: string;
  label: string;
  section: string;
  kind: MetricKind;
};

type RowState =
  | { status: "loading" }
  | { status: "ready"; data: StockDetail }
  | { status: "error"; message: string };

const DEFAULT_TICKERS = ["AAPL", "MSFT", "GOOGL"];
const DEFAULT_METRICS = [
  "metrics.valuation.pe_ttm",
  "metrics.valuation.p_fcf",
  "metrics.valuation.p_book",
];
const VISIBLE_TICKER_COLUMNS = 12;
const METRIC_COLUMN_WIDTH = 180;
const TICKER_COLUMN_WIDTH = 112;

const METRIC_CATALOG: MetricDef[] = [
  metric("Valuation", "metrics.valuation.pe_ttm", "P/E TTM", "multiple"),
  metric("Valuation", "metrics.valuation.p_fcf", "P/FCF", "multiple"),
  metric("Valuation", "metrics.valuation.p_book", "P/B", "multiple"),
  metric("Valuation", "metrics.valuation.peg", "PEG", "number"),
  metric("Valuation", "metrics.valuation.p_sales", "P/Sales", "multiple"),
  metric("Valuation", "metrics.valuation.ev_ebitda", "EV/EBITDA", "multiple"),
  metric("Valuation", "metrics.valuation.ev_ebit", "EV/EBIT", "multiple"),
  metric("Valuation", "metrics.valuation.ev_fcf", "EV/FCF", "multiple"),
  metric("Valuation", "metrics.valuation.ev_sales", "EV/Sales", "multiple"),
  metric("Valuation", "metrics.valuation.earnings_yield", "Earnings Yield", "percent"),
  metric("Valuation", "metrics.valuation.fcf_yield", "FCF Yield", "percent"),
  metric("Valuation", "metrics.valuation.owner_earnings_yield", "Owner Earnings Yield", "percent"),
  metric("Valuation", "metrics.valuation.dividend_yield", "Dividend Yield", "percent"),
  metric("Valuation", "metrics.valuation.market_cap", "Market Cap", "money"),
  metric("Valuation", "metrics.valuation.enterprise_value", "Enterprise Value", "money"),
  metric("Valuation", "metrics.valuation.net_cash", "Net Cash", "money"),
  metric("Valuation", "metrics.valuation.shares_outstanding", "Shares Outstanding", "number"),

  metric("Margins", "metrics.margins.gross", "Gross Margin", "percent"),
  metric("Margins", "metrics.margins.ebitda", "EBITDA Margin", "percent"),
  metric("Margins", "metrics.margins.ebit", "EBIT Margin", "percent"),
  metric("Margins", "metrics.margins.net", "Net Margin", "percent"),
  metric("Margins", "metrics.margins.fcf", "FCF Margin", "percent"),

  metric("Returns", "metrics.returns.roic", "ROIC", "percent"),
  metric("Returns", "metrics.returns.roce", "ROCE", "percent"),
  metric("Returns", "metrics.returns.roe", "ROE", "percent"),
  metric("Returns", "metrics.returns.roa", "ROA", "percent"),
  metric("Returns", "metrics.returns.asset_turnover", "Asset Turnover", "multiple"),

  metric("Cash Conversion", "metrics.quality.fcf_to_ni", "FCF / Net Income", "percent"),
  metric("Cash Conversion", "metrics.quality.sbc_to_ni", "SBC / Net Income", "percent"),
  metric("Cash Conversion", "metrics.quality.sbc_to_revenue", "SBC / Revenue", "percent"),
  metric("Cash Conversion", "metrics.quality.capex_to_da", "Capex / D&A", "multiple"),

  metric("Growth", "metrics.growth.revenue_1y", "Revenue 1Y CAGR", "percent"),
  metric("Growth", "metrics.growth.revenue_3y", "Revenue 3Y CAGR", "percent"),
  metric("Growth", "metrics.growth.revenue_5y", "Revenue 5Y CAGR", "percent"),
  metric("Growth", "metrics.growth.eps_1y", "EPS 1Y CAGR", "percent"),
  metric("Growth", "metrics.growth.eps_3y", "EPS 3Y CAGR", "percent"),
  metric("Growth", "metrics.growth.eps_5y", "EPS 5Y CAGR", "percent"),
  metric("Growth", "metrics.growth.fcf_1y", "FCF 1Y CAGR", "percent"),
  metric("Growth", "metrics.growth.fcf_3y", "FCF 3Y CAGR", "percent"),
  metric("Growth", "metrics.growth.fcf_5y", "FCF 5Y CAGR", "percent"),
  metric("Growth", "metrics.growth.dividend_3y", "Dividend 3Y CAGR", "percent"),
  metric("Growth", "metrics.growth.market_cap_3y", "Market Cap 3Y CAGR", "percent"),
  metric("Growth", "metrics.growth.shares_out_3y", "Shares Out. 3Y CAGR", "percent"),
  metric("Growth", "metrics.growth.total_liabilities_3y", "Total Liabilities 3Y CAGR", "percent"),
  metric("Growth", "metrics.growth.revenue_yoy", "Revenue YoY", "percent"),
  metric("Growth", "metrics.growth.fcf_positive_yoy_years", "FCF YoY Increases", "integer"),

  metric("Balance Sheet", "metrics.balance_sheet.cash_and_st_invest", "Cash & ST Investments", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.total_debt", "Total Debt", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.net_cash", "Net Cash / Debt", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.total_assets", "Total Assets", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.current_assets", "Current Assets", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.total_liabilities", "Total Liabilities", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.total_equity", "Total Equity", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.net_current_asset_value", "NCAV", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.ncav_to_market_cap", "NCAV / Market Cap", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.goodwill_and_intangibles", "Goodwill & Intangibles", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.tangible_book_per_share", "Tangible Book / Share", "price"),
  metric("Balance Sheet", "metrics.balance_sheet.debt_to_equity", "Debt / Equity", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.net_debt_to_ebitda", "Net Debt / EBITDA", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.interest_coverage", "Interest Coverage", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.current_ratio", "Current Ratio", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.quick_ratio", "Quick Ratio", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.as_of", "Balance Sheet Date", "date"),

  metric("Capital Allocation", "metrics.capital_allocation.capex", "Capex", "money"),
  metric("Capital Allocation", "metrics.capital_allocation.capex_to_revenue", "Capex / Revenue", "percent"),
  metric("Capital Allocation", "metrics.capital_allocation.sbc", "SBC", "money"),
  metric("Capital Allocation", "metrics.capital_allocation.dividends_paid", "Dividends Paid", "money"),
  metric("Capital Allocation", "metrics.capital_allocation.buybacks", "Buybacks", "money"),
  metric("Capital Allocation", "metrics.capital_allocation.total_returned", "Total Returned", "money"),
  metric("Capital Allocation", "metrics.capital_allocation.shareholder_yield", "Shareholder Yield", "percent"),

  metric("Dividends", "metrics.dividends.annual_dps", "TTM DPS", "price"),
  metric("Dividends", "metrics.dividends.yield_", "Dividend Yield", "percent"),
  metric("Dividends", "metrics.dividends.payout_ratio", "Payout Ratio", "percent"),
  metric("Dividends", "company.dividend_yield_forward", "Forward Dividend Yield", "percent"),
  metric("Dividends", "company.dividend_yield_5y_avg", "5Y Avg Dividend Yield", "percent"),
  metric("Dividends", "company.ex_dividend_date", "Ex-Dividend Date", "date"),

  metric("TTM Statement", "metrics.ttm.revenue", "Revenue TTM", "money"),
  metric("TTM Statement", "metrics.ttm.gross_profit", "Gross Profit TTM", "money"),
  metric("TTM Statement", "metrics.ttm.operating_income", "Operating Income TTM", "money"),
  metric("TTM Statement", "metrics.ttm.net_income", "Net Income TTM", "money"),
  metric("TTM Statement", "metrics.ttm.ebitda", "EBITDA TTM", "money"),
  metric("TTM Statement", "metrics.ttm.cfo", "CFO TTM", "money"),
  metric("TTM Statement", "metrics.ttm.capex", "Capex TTM", "money"),
  metric("TTM Statement", "metrics.ttm.fcf", "FCF TTM", "money"),
  metric("TTM Statement", "metrics.ttm.sbc", "SBC TTM", "money"),
  metric("TTM Statement", "metrics.ttm.rnd", "R&D TTM", "money"),
  metric("TTM Statement", "metrics.ttm.sga", "SG&A TTM", "money"),
  metric("TTM Statement", "metrics.ttm.eps_diluted", "EPS Diluted TTM", "number"),
  metric("TTM Statement", "metrics.ttm.shares_diluted", "Shares Diluted TTM", "number"),
  metric("TTM Statement", "metrics.ttm.dividends_paid", "Dividends Paid TTM", "money"),
  metric("TTM Statement", "metrics.ttm.buybacks", "Buybacks TTM", "money"),

  metric("52-Week", "metrics.fifty_two_week.low", "52W Low", "price"),
  metric("52-Week", "metrics.fifty_two_week.high", "52W High", "price"),
  metric("Quote", "quote.price", "Price", "price"),
  metric("Quote", "quote.change", "1D Change", "price"),
  metric("Quote", "quote.change_percent", "1D Change %", "percentPoints"),
  metric("Quote", "quote.previous_close", "Previous Close", "price"),
  metric("Quote", "quote.day_open", "Day Open", "price"),
  metric("Quote", "quote.day_high", "Day High", "price"),
  metric("Quote", "quote.day_low", "Day Low", "price"),

  metric("Ownership", "company.float_pct", "Float %", "percent"),
  metric("Ownership", "company.insiders_pct", "Insiders %", "percent"),
  metric("Ownership", "company.institutions_pct", "Institutions %", "percent"),
  metric("Ownership", "company.institutions_float_pct", "Institutions / Float", "percent"),
  metric("Ownership", "company.float_shares", "Float Shares", "number"),
  metric("Ownership", "company.employees", "Employees", "integer"),

];

export default function ComparePage() {
  const { comparisons, saveComparison, removeComparison } = useSavedComparisons();
  const [hydrated, setHydrated] = useState(false);
  const [tickers, setTickers] = useState<string[]>(DEFAULT_TICKERS);
  const [draft, setDraft] = useState("");
  const [rows, setRows] = useState<Record<string, RowState>>({});
  const [selectedMetricPaths, setSelectedMetricPaths] = useState<string[]>(DEFAULT_METRICS);
  const [metricQuery, setMetricQuery] = useState("");
  const [metricMenuOpen, setMetricMenuOpen] = useState(false);
  const [chartMetricPath, setChartMetricPath] = useState(DEFAULT_METRICS[0]);
  const [chartMetricPaths, setChartMetricPaths] = useState<string[]>([]);
  const [tickerResults, setTickerResults] = useState<SearchResult[]>([]);
  const [tickerMenuOpen, setTickerMenuOpen] = useState(false);
  const [tickerHighlight, setTickerHighlight] = useState(0);
  const [comparisonLabel, setComparisonLabel] = useState("");
  const [comparisonMenuOpen, setComparisonMenuOpen] = useState(false);
  const [activeComparisonId, setActiveComparisonId] = useState<string | null>(null);
  const tickerMenuRef = useRef<HTMLDivElement>(null);
  const metricMenuRef = useRef<HTMLDivElement>(null);
  const comparisonMenuRef = useRef<HTMLDivElement>(null);

  const tickersKey = tickers.join("|");
  const selectedMetricsKey = selectedMetricPaths.join("|");
  const activeComparison =
    comparisons.find((comparison) => comparison.id === activeComparisonId) ?? null;
  const defaultComparisonLabel = tickers.length ? tickers.join(", ") : "Saved comparison";

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = parseTickerList(params.get("tickers") || "");
    const metricsFromUrl = parseMetricList(params.get("metrics") || "");
    if (fromUrl.length) setTickers(fromUrl);
    if (metricsFromUrl.length) setSelectedMetricPaths(metricsFromUrl);
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    const params = new URLSearchParams();
    if (tickers.length) params.set("tickers", tickers.join(","));
    if (selectedMetricPaths.length) params.set("metrics", selectedMetricPaths.join(","));
    const next = `/compare?${params.toString()}`;
    window.history.replaceState(null, "", next);
  }, [hydrated, selectedMetricsKey, tickersKey, selectedMetricPaths, tickers]);

  useEffect(() => {
    if (!hydrated) return;
    if (tickers.length === 0) {
      setRows({});
      return;
    }

    const ac = new AbortController();
    setRows(Object.fromEntries(tickers.map((ticker) => [ticker, { status: "loading" }])));

    Promise.all(
      tickers.map(async (ticker) => {
        try {
          const data = await getStock(ticker, { signal: ac.signal });
          return [ticker, { status: "ready", data } satisfies RowState] as const;
        } catch (error: any) {
          if (ac.signal.aborted) return null;
          const message = error?.message || "Data unavailable";
          return [ticker, { status: "error", message } satisfies RowState] as const;
        }
      }),
    ).then((pairs) => {
      if (ac.signal.aborted) return;
      const next: Record<string, RowState> = {};
      for (const pair of pairs) {
        if (!pair) continue;
        next[pair[0]] = pair[1];
      }
      setRows(next);
    });

    return () => ac.abort();
  }, [hydrated, tickersKey, tickers]);

  useEffect(() => {
    if (draft.trim().length < 1) {
      setTickerResults([]);
      setTickerMenuOpen(false);
      return;
    }
    const query = draft.split(",").at(-1)?.trim() || draft.trim();
    if (!query) {
      setTickerResults([]);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      try {
        const response = await search(query);
        if (!cancelled) {
          setTickerResults(response.results);
          setTickerMenuOpen(response.results.length > 0);
          setTickerHighlight(0);
        }
      } catch {
        if (!cancelled) setTickerResults([]);
      }
    }, 120);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [draft]);

  useEffect(() => {
    if (!tickerMenuOpen) return;
    const onPointerDown = (event: MouseEvent) => {
      if (!tickerMenuRef.current?.contains(event.target as Node)) {
        setTickerMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [tickerMenuOpen]);

  useEffect(() => {
    if (!metricMenuOpen) return;
    const onPointerDown = (event: MouseEvent) => {
      if (!metricMenuRef.current?.contains(event.target as Node)) {
        setMetricMenuOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMetricMenuOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [metricMenuOpen]);

  useEffect(() => {
    if (!comparisonMenuOpen) return;
    const onPointerDown = (event: MouseEvent) => {
      if (!comparisonMenuRef.current?.contains(event.target as Node)) {
        setComparisonMenuOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setComparisonMenuOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [comparisonMenuOpen]);

  const loadedDetails = useMemo(
    () =>
      tickers
        .map((ticker) => rows[ticker])
        .filter((row): row is { status: "ready"; data: StockDetail } => row?.status === "ready")
        .map((row) => row.data),
    [rows, tickers],
  );

  const metricOptions = useMemo(
    () => mergeMetrics([...METRIC_CATALOG, ...loadedDetails.flatMap(extractMetricOptions)]),
    [loadedDetails],
  );

  const optionByPath = useMemo(() => {
    const map = new Map<string, MetricDef>();
    for (const option of metricOptions) map.set(option.path, option);
    return map;
  }, [metricOptions]);

  const selectedMetrics = useMemo(
    () => selectedMetricPaths.map((path) => optionByPath.get(path) ?? fallbackMetric(path)),
    [optionByPath, selectedMetricPaths],
  );

  const filteredMetricGroups = useMemo(() => {
    const q = metricQuery.trim().toLowerCase();
    const filtered = q
      ? metricOptions.filter((option) =>
          `${option.section} ${option.label} ${option.path}`.toLowerCase().includes(q),
        )
      : metricOptions;
    return groupBySection(filtered);
  }, [metricOptions, metricQuery]);

  const chartMetricOptions = useMemo(
    () => metricOptions.filter((option) => isChartableMetric(option)),
    [metricOptions],
  );

  const chartMetrics = useMemo(
    () => chartMetricPaths.map((path) => optionByPath.get(path) ?? fallbackMetric(path)),
    [chartMetricPaths, optionByPath],
  );

  function submitTickers(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const pick = tickerMenuOpen ? tickerResults[tickerHighlight] || tickerResults[0] : null;
    if (pick) {
      addTicker(pick.ticker);
      return;
    }
    addTickers(draft);
  }

  function addTicker(ticker: string) {
    const normalized = normalizeTicker(ticker);
    if (!normalized) return;
    setTickers((current) => unique([...current, normalized]));
    setDraft("");
    setTickerResults([]);
    setTickerMenuOpen(false);
  }

  function addTickers(raw: string) {
    const additions = parseTickerList(raw);
    if (!additions.length) return;
    setTickers((current) => unique([...current, ...additions]));
    setDraft("");
    setTickerResults([]);
    setTickerMenuOpen(false);
  }

  function removeTicker(ticker: string) {
    setTickers((current) => current.filter((item) => item !== ticker));
  }

  function sortColumnsByMetric(metricDef: MetricDef, direction: "asc" | "desc") {
    setTickers((current) =>
      [...current].sort((a, b) => compareTickersByMetric(a, b, rows, metricDef, direction)),
    );
  }

  function shuffleTickerColumns() {
    setTickers((current) => shuffleArray(current));
  }

  function toggleMetric(path: string) {
    setSelectedMetricPaths((current) =>
      current.includes(path) ? current.filter((item) => item !== path) : [...current, path],
    );
  }

  function addBarChart() {
    if (!chartMetricPath) return;
    setChartMetricPaths((current) =>
      current.includes(chartMetricPath) ? current : [...current, chartMetricPath],
    );
  }

  function removeBarChart(path: string) {
    setChartMetricPaths((current) => current.filter((item) => item !== path));
  }

  function saveCurrentComparison() {
    if (tickers.length === 0 || selectedMetricPaths.length === 0) return;
    const saved = saveComparison({
      label: comparisonLabel.trim() || defaultComparisonLabel,
      tickers,
      metrics: selectedMetricPaths,
    });
    setActiveComparisonId(saved.id);
    setComparisonLabel("");
    setComparisonMenuOpen(false);
  }

  function loadComparison(comparison: SavedComparison) {
    setTickers(comparison.tickers);
    setSelectedMetricPaths(comparison.metrics.length ? comparison.metrics : DEFAULT_METRICS);
    setActiveComparisonId(comparison.id);
    setComparisonMenuOpen(false);
    setMetricMenuOpen(false);
    setMetricQuery("");
  }

  return (
    <div className="space-y-8 animate-rise">
      <div>
        <h1 className="display text-4xl leading-[1.05] tracking-tight-2 md:text-5xl">
          Compare stocks across metrics
        </h1>
        <div className="hairline mt-8" />
      </div>

      <div className="space-y-5">
        <section className="card overflow-visible p-4">
          <div className="mono mb-2 flex items-center gap-2 text-[10px] uppercase tracking-[0.16em] text-[var(--text-dim)]">
            <Bookmark className="h-3.5 w-3.5" />
            Saved comparisons
          </div>
          <div className="grid gap-2 lg:grid-cols-[minmax(0,1fr)_minmax(220px,320px)_auto]">
            <div ref={comparisonMenuRef} className="relative min-w-0">
              <button
                type="button"
                onClick={() => setComparisonMenuOpen((open) => !open)}
                className="flex w-full items-center justify-between gap-3 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3 py-2 text-left text-sm transition-colors duration-300 ease-smooth hover:border-[var(--border-strong)]"
              >
                <span className="min-w-0 truncate text-white">
                  {activeComparison?.label ?? "Saved comparisons"}
                </span>
                <span className="flex shrink-0 items-center gap-2 text-xs text-[var(--text-fade)]">
                  {comparisons.length}
                  <ChevronDown
                    className={cn(
                      "h-3.5 w-3.5 transition-transform duration-200",
                      comparisonMenuOpen ? "rotate-180" : "",
                    )}
                  />
                </span>
              </button>

              {comparisonMenuOpen && (
                <div className="dropdown-panel absolute left-0 right-0 top-full z-50 mt-2 max-h-[320px] overflow-y-auto rounded-lg p-2">
                  {comparisons.length === 0 ? (
                    <div className="rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)] px-3 py-3 text-sm text-[var(--text-dim)]">
                      No saved comparisons.
                    </div>
                  ) : (
                    <div className="space-y-1">
                      {comparisons.map((comparison) => (
                        <div
                          key={comparison.id}
                          className={cn(
                            "group flex items-start gap-2 rounded-md border px-3 py-2 transition-colors duration-200",
                            activeComparisonId === comparison.id
                              ? "border-[var(--border-strong)] bg-white/[0.06]"
                              : "border-transparent hover:border-[var(--border)] hover:bg-white/[0.03]",
                          )}
                        >
                          <button
                            type="button"
                            onClick={() => loadComparison(comparison)}
                            className="min-w-0 flex-1 text-left"
                          >
                            <span className="block truncate text-sm font-medium text-white">
                              {comparison.label}
                            </span>
                            <span className="mono mt-1 block truncate text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)]">
                              {comparison.tickers.join(", ")} · {comparison.metrics.length} metrics
                            </span>
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              removeComparison(comparison.id);
                              if (activeComparisonId === comparison.id) setActiveComparisonId(null);
                            }}
                            className="rounded-md p-1 text-[var(--text-fade)] opacity-100 hover:bg-white/10 hover:text-red-300 md:opacity-0 md:group-hover:opacity-100"
                            aria-label={`Delete ${comparison.label}`}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            <input
              value={comparisonLabel}
              onChange={(event) => setComparisonLabel(event.target.value)}
              placeholder="Name comparison"
              className="min-w-0 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3 py-2 text-sm text-white outline-none placeholder:text-[var(--text-fade)] focus:border-[var(--border-strong)]"
            />

            <button
              type="button"
              onClick={saveCurrentComparison}
              disabled={tickers.length === 0 || selectedMetricPaths.length === 0}
              className="inline-flex items-center justify-center gap-2 rounded-lg border border-[var(--border-strong)] bg-white px-4 py-2 text-sm font-medium text-black transition-colors duration-300 ease-smooth hover:bg-white/90 disabled:cursor-not-allowed disabled:opacity-45"
            >
              <Save className="h-4 w-4" />
              Save
            </button>
          </div>
        </section>

        <section className="card p-4">
          <div className="min-w-0">
            <div className="mono mb-2 flex items-center gap-2 text-[10px] uppercase tracking-[0.16em] text-[var(--text-dim)]">
              <Columns3 className="h-3.5 w-3.5" />
              Ticker set
            </div>
            <form onSubmit={submitTickers} className="flex flex-col gap-2 sm:flex-row">
              <div ref={tickerMenuRef} className="relative min-w-0 flex-1">
                <div className="group flex min-w-0 items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3 py-2 transition-colors duration-300 ease-smooth focus-within:border-[var(--border-strong)]">
                  <Search className="h-4 w-4 shrink-0 text-[var(--text-fade)] group-focus-within:text-white" />
                  <input
                    value={draft}
                    onChange={(event) => setDraft(event.target.value)}
                    onFocus={() => tickerResults.length > 0 && setTickerMenuOpen(true)}
                    onKeyDown={(event) => {
                      if (event.key === "ArrowDown") {
                        event.preventDefault();
                        setTickerMenuOpen(tickerResults.length > 0);
                        setTickerHighlight((index) => Math.min(index + 1, tickerResults.length - 1));
                      } else if (event.key === "ArrowUp") {
                        event.preventDefault();
                        setTickerHighlight((index) => Math.max(index - 1, 0));
                      } else if (event.key === "Escape") {
                        setTickerMenuOpen(false);
                      }
                    }}
                    placeholder="Add tickers, separated by commas"
                    className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-[var(--text-fade)]"
                  />
                </div>
                {tickerMenuOpen && tickerResults.length > 0 && (
                  <div className="dropdown-panel absolute left-0 right-0 top-full z-50 mt-2 max-h-[320px] overflow-y-auto rounded-lg p-1">
                    {tickerResults.map((result, index) => (
                      <button
                        key={result.ticker}
                        type="button"
                        onMouseEnter={() => setTickerHighlight(index)}
                        onClick={() => addTicker(result.ticker)}
                        className={cn(
                          "flex w-full items-center justify-between gap-3 rounded-md px-3 py-2.5 text-left text-sm transition-colors duration-200 ease-smooth",
                          index === tickerHighlight
                            ? "bg-white/[0.06] text-white"
                            : "text-[var(--text-dim)] hover:bg-white/[0.03]",
                        )}
                      >
                        <span className="mono shrink-0 font-medium tracking-wide text-white">
                          {result.ticker}
                        </span>
                        <span className="min-w-0 flex-1 truncate text-[var(--text-dim)]">
                          {result.name}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-2 rounded-lg border border-[var(--border-strong)] bg-white px-4 py-2 text-sm font-medium text-black transition-colors duration-300 ease-smooth hover:bg-white/90"
              >
                <Plus className="h-4 w-4" />
                Add
              </button>
            </form>
          </div>

        </section>

        <section className="card overflow-visible">
          <div className="card-head justify-between">
            <span className="flex items-center gap-2">
              <SlidersHorizontal className="h-3.5 w-3.5" />
              Metrics
            </span>
            <span className="text-[10px] text-[var(--text-fade)]">
              {selectedMetricPaths.length} selected
            </span>
          </div>
          <div className="border-b border-[var(--border)] p-4">
            <div ref={metricMenuRef} className="relative">
              <div
                className="group flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3 py-2 focus-within:border-[var(--border-strong)]"
                onClick={() => setMetricMenuOpen(true)}
              >
                <Search className="h-3.5 w-3.5 text-[var(--text-fade)] group-focus-within:text-white" />
                <input
                  value={metricQuery}
                  onChange={(event) => {
                    setMetricQuery(event.target.value);
                    setMetricMenuOpen(true);
                  }}
                  onFocus={() => setMetricMenuOpen(true)}
                  placeholder="Search equity-sheet metrics"
                  className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-[var(--text-fade)]"
                />
              </div>

              {metricMenuOpen && (
                <div className="dropdown-panel mt-2 max-h-[420px] overflow-y-auto rounded-lg p-4">
                  {filteredMetricGroups.length === 0 ? (
                    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] p-4 text-sm text-[var(--text-dim)]">
                      No metrics match that search.
                    </div>
                  ) : (
                    <div className="columns-1 gap-4 md:columns-2 xl:columns-3">
                      {filteredMetricGroups.map((group) => (
                        <div key={group.section} className="mb-4 break-inside-avoid">
                          <div className="mono mb-1.5 text-[9px] uppercase tracking-[0.16em] text-[var(--text-fade)]">
                            {group.section}
                          </div>
                          <div className="space-y-1">
                            {group.options.map((option) => {
                              const active = selectedMetricPaths.includes(option.path);
                              return (
                                <button
                                  key={option.path}
                                  type="button"
                                  onClick={() => toggleMetric(option.path)}
                                  className={cn(
                                    "flex w-full items-start gap-2 rounded-md border px-2.5 py-2 text-left transition-colors duration-200 ease-smooth",
                                    active
                                      ? "border-[var(--border-strong)] bg-white/[0.06]"
                                      : "border-transparent hover:border-[var(--border)] hover:bg-white/[0.03]",
                                  )}
                                >
                                  <span
                                    className={cn(
                                      "mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border",
                                      active
                                        ? "border-white bg-white text-black"
                                        : "border-[var(--border-strong)] text-transparent",
                                    )}
                                  >
                                    <Check className="h-3 w-3" />
                                  </span>
                                  <span className="min-w-0">
                                    <span className="block text-sm text-white">{option.label}</span>
                                    <span className="mono mt-0.5 block truncate text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)]">
                                      {displayPath(option.path)}
                                    </span>
                                  </span>
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
            <div className="mt-3 flex gap-2">
              <button
                type="button"
                onClick={() => setSelectedMetricPaths(DEFAULT_METRICS)}
                className="pill"
              >
                Defaults
              </button>
              <button
                type="button"
                onClick={() => setSelectedMetricPaths([])}
                className="pill"
              >
                Clear
              </button>
            </div>
          </div>
          <div className="p-4">
            <CompareTable
          tickers={tickers}
          rows={rows}
          metrics={selectedMetrics}
          onRemoveTicker={removeTicker}
          onShuffleTickers={shuffleTickerColumns}
          onSortMetric={sortColumnsByMetric}
        />
          </div>
        </section>

        <section className="card p-4">
          <div className="mb-3 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
            <div className="min-w-0 flex-1">
              <div className="mono mb-2 flex items-center gap-2 text-[10px] uppercase tracking-[0.16em] text-[var(--text-dim)]">
                <BarChart3 className="h-3.5 w-3.5" />
                Bar charts
              </div>
              <div className="flex flex-col gap-2 sm:flex-row">
                <select
                  value={chartMetricPath}
                  onChange={(event) => setChartMetricPath(event.target.value)}
                  className="select-panel min-w-0 flex-1 rounded-lg border px-3 py-2 text-sm outline-none focus:border-[var(--border-strong)]"
                >
                  {chartMetricOptions.map((option) => (
                    <option key={option.path} value={option.path}>
                      {option.section} · {option.label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={addBarChart}
                  disabled={!chartMetricPath}
                  className="inline-flex items-center justify-center gap-2 rounded-lg border border-[var(--border-strong)] bg-white px-4 py-2 text-sm font-medium text-black transition-colors duration-300 ease-smooth hover:bg-white/90 disabled:cursor-not-allowed disabled:opacity-45"
                >
                  <Plus className="h-4 w-4" />
                  Add chart
                </button>
              </div>
            </div>
          </div>

          {chartMetrics.length === 0 ? (
            <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] p-4 text-sm text-[var(--text-dim)]">
              Pick a metric to create a bar chart across the current tickers.
            </div>
          ) : (
            <div className="grid gap-3 xl:grid-cols-2">
              {chartMetrics.map((metricDef) => (
                <CompareBarChart
                  key={metricDef.path}
                  metric={metricDef}
                  rows={rows}
                  tickers={tickers}
                  onRemove={() => removeBarChart(metricDef.path)}
                />
              ))}
            </div>
          )}
        </section>

      </div>
    </div>
  );
}

function CompareTable({
  tickers,
  rows,
  metrics,
  onRemoveTicker,
  onShuffleTickers,
  onSortMetric,
}: {
  tickers: string[];
  rows: Record<string, RowState>;
  metrics: MetricDef[];
  onRemoveTicker: (ticker: string) => void;
  onShuffleTickers: () => void;
  onSortMetric: (metric: MetricDef, direction: "asc" | "desc") => void;
}) {
  if (tickers.length === 0) {
    return (
      <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] p-10 text-center">
        <div className="eyebrow">No tickers</div>
        <p className="mt-4 text-[var(--text-dim)]">Add a ticker set to start comparing.</p>
      </div>
    );
  }

  if (metrics.length === 0) {
    return (
      <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] p-10 text-center">
        <div className="eyebrow">No metrics</div>
        <p className="mt-4 text-[var(--text-dim)]">Pick one or more equity-sheet metrics.</p>
      </div>
    );
  }

  const tableMinWidth =
    tickers.length > VISIBLE_TICKER_COLUMNS
      ? METRIC_COLUMN_WIDTH + tickers.length * TICKER_COLUMN_WIDTH
      : undefined;

  return (
    <div className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)]">
      <table
        className="w-full border-collapse text-sm"
        style={tableMinWidth ? { minWidth: tableMinWidth } : undefined}
      >
        <thead>
          <tr className="border-b border-[var(--border)] text-[var(--text-dim)]">
            <th className="sticky left-0 z-10 w-[180px] min-w-[180px] bg-[var(--bg-elev)] px-3 py-3 text-left text-[11px] uppercase tracking-widest">
              <div className="flex items-center justify-between gap-2">
                <span>Metric</span>
                <button
                  type="button"
                  onClick={onShuffleTickers}
                  className="rounded-md border border-[var(--border)] p-1 text-[var(--text-dim)] hover:border-[var(--border-strong)] hover:text-white"
                  title="Shuffle columns"
                  aria-label="Shuffle ticker columns"
                >
                  <Shuffle className="h-3.5 w-3.5" />
                </button>
              </div>
            </th>
            {tickers.map((ticker) => {
              const state = rows[ticker];
              const data = state?.status === "ready" ? state.data : null;
              return (
                <th
                  key={ticker}
                  className="min-w-[112px] border-l border-[var(--border)] px-2.5 py-3 text-left align-top"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <Link
                        href={`/stock/${ticker}`}
                        className="mono text-sm font-semibold text-white hover:text-brand-300"
                      >
                        {ticker}
                      </Link>
                      <div className="mt-1 max-w-[96px] truncate text-[11px] font-normal normal-case tracking-normal text-[var(--text-dim)]">
                        {data?.company.name || statusLabel(state)}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      {data?.data_source === "yfinance_intl" ? (
                        <span className="rounded-full border border-amber-400/25 bg-amber-400/10 px-2 py-0.5 text-[9px] uppercase tracking-[0.12em] text-amber-200">
                          Intl
                        </span>
                      ) : null}
                      <button
                        type="button"
                        onClick={() => onRemoveTicker(ticker)}
                        className="rounded-full p-0.5 text-[var(--text-fade)] hover:bg-white/10 hover:text-red-300"
                        aria-label={`Remove ${ticker}`}
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                  {data ? (
                    <div className="mt-2 flex items-center gap-2 text-xs font-normal text-[var(--text-fade)]">
                      <BarChart3 className="h-3.5 w-3.5" />
                      <span>{fmtMoney(data.quote.price)}</span>
                    </div>
                  ) : null}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {metrics.map((metricDef) => (
            <tr
              key={metricDef.path}
              className="border-b border-[var(--border)] last:border-b-0 hover:bg-[var(--bg-elev-2)]/60"
            >
              <th className="sticky left-0 z-10 bg-[var(--bg-elev)] px-3 py-3 text-left align-top font-normal">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="font-medium text-white">{metricDef.label}</div>
                    <div className="mono mt-1 text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)]">
                      {metricDef.section}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    <button
                      type="button"
                      onClick={() => onSortMetric(metricDef, "asc")}
                      className="rounded-md border border-[var(--border)] p-1 text-[var(--text-dim)] hover:border-[var(--border-strong)] hover:text-white"
                      title={`Sort ${metricDef.label} ascending`}
                      aria-label={`Sort ${metricDef.label} ascending`}
                    >
                      <ArrowUp className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onSortMetric(metricDef, "desc")}
                      className="rounded-md border border-[var(--border)] p-1 text-[var(--text-dim)] hover:border-[var(--border-strong)] hover:text-white"
                      title={`Sort ${metricDef.label} descending`}
                      aria-label={`Sort ${metricDef.label} descending`}
                    >
                      <ArrowDown className="h-3 w-3" />
                    </button>
                  </div>
                </div>
              </th>
              {tickers.map((ticker) => {
                const state = rows[ticker];
                return (
                  <td
                    key={`${metricDef.path}-${ticker}`}
                    className="border-l border-[var(--border)] px-2.5 py-3 text-right align-top"
                  >
                    <MetricValue metric={metricDef} state={state} />
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MetricValue({ metric: metricDef, state }: { metric: MetricDef; state?: RowState }) {
  if (!state || state.status === "loading") {
    return <span className="text-[var(--text-fade)]">Loading...</span>;
  }
  if (state.status === "error") {
    return <span className="text-red-300">Unavailable</span>;
  }
  const value = getPathValue(state.data, metricDef.path);
  const formatted = formatMetricValue(value, metricDef);
  const muted = formatted === "-";
  return (
    <span className={cn("mono tnum tabular-nums", muted ? "text-[var(--text-fade)]" : "text-white")}>
      {formatted}
    </span>
  );
}

function CompareBarChart({
  metric,
  rows,
  tickers,
  onRemove,
}: {
  metric: MetricDef;
  rows: Record<string, RowState>;
  tickers: string[];
  onRemove: () => void;
}) {
  const data = tickers
    .map((ticker) => {
      const state = rows[ticker];
      if (!state || state.status !== "ready") return null;
      const value = chartNumericValue(getPathValue(state.data, metric.path), metric);
      if (value == null) return null;
      return {
        ticker,
        value,
        formatted: formatMetricValue(getPathValue(state.data, metric.path), metric),
      };
    })
    .filter((row): row is { ticker: string; value: number; formatted: string } => row !== null);

  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] p-4">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate text-sm font-medium text-white">{metric.label}</div>
          <div className="mono mt-1 text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)]">
            {metric.section}
          </div>
        </div>
        <button
          type="button"
          onClick={onRemove}
          className="rounded-full p-1 text-[var(--text-fade)] hover:bg-white/10 hover:text-red-300"
          aria-label={`Remove ${metric.label} chart`}
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="h-64">
        {data.length === 0 ? (
          <div className="grid h-full place-items-center text-sm text-[var(--text-dim)]">
            No numeric values available for this metric yet.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
              <CartesianGrid stroke="rgba(255,255,255,0.08)" vertical={false} />
              <XAxis
                dataKey="ticker"
                stroke="rgba(255,255,255,0.42)"
                tickLine={false}
                axisLine={{ stroke: "rgba(255,255,255,0.12)" }}
                fontSize={11}
              />
              <YAxis
                stroke="rgba(255,255,255,0.42)"
                tickLine={false}
                axisLine={false}
                fontSize={11}
                width={54}
                tickFormatter={(value) => chartAxisValue(Number(value), metric)}
              />
              <Tooltip
                cursor={{ fill: "rgba(255,255,255,0.04)" }}
                contentStyle={{
                  background: "#050608",
                  border: "1px solid rgba(255,255,255,0.18)",
                  borderRadius: 8,
                  color: "#fff",
                }}
                formatter={(_, __, item: any) => [item?.payload?.formatted ?? "-", metric.label]}
                labelStyle={{ color: "rgba(255,255,255,0.62)" }}
              />
              <Bar dataKey="value" fill="#60a5fa" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}

function metric(section: string, path: string, label: string, kind: MetricKind): MetricDef {
  return { section, path, label, kind };
}

function normalizeTicker(value: string) {
  return value.toUpperCase().trim();
}

function parseTickerList(value: string) {
  return unique(
    value
      .split(/[,\s]+/)
      .map(normalizeTicker)
      .filter((ticker) => ticker.length > 0),
  );
}

function parseMetricList(value: string) {
  return unique(
    value
      .split(",")
      .map((path) => path.trim())
      .filter(Boolean),
  );
}

function unique(values: string[]) {
  return Array.from(new Set(values));
}

function mergeMetrics(options: MetricDef[]) {
  const byPath = new Map<string, MetricDef>();
  for (const option of options) {
    if (!byPath.has(option.path)) byPath.set(option.path, option);
  }
  return Array.from(byPath.values()).sort((a, b) => {
    const section = a.section.localeCompare(b.section);
    if (section !== 0) return section;
    return a.label.localeCompare(b.label);
  });
}

function groupBySection(options: MetricDef[]) {
  const groups = new Map<string, MetricDef[]>();
  for (const option of options) {
    groups.set(option.section, [...(groups.get(option.section) ?? []), option]);
  }
  return Array.from(groups.entries()).map(([section, groupOptions]) => ({
    section,
    options: groupOptions,
  }));
}

function extractMetricOptions(data: StockDetail): MetricDef[] {
  const out: MetricDef[] = [];
  const roots: Array<[string, unknown]> = [
    ["metrics", data.metrics],
    ["quote", data.quote],
    ["company", data.company],
  ];
  for (const [root, value] of roots) walkMetricValue(value, root, out);
  return out;
}

function walkMetricValue(value: unknown, path: string, out: MetricDef[]) {
  if (value == null) return;
  if (Array.isArray(value)) return;
  const type = typeof value;
  if (type === "number" || type === "string" || type === "boolean") {
    if (shouldSkipPath(path, value)) return;
    out.push({
      path,
      label: labelForPath(path),
      section: sectionForPath(path),
      kind: inferKind(path, value),
    });
    return;
  }
  if (type !== "object") return;

  for (const [key, nested] of Object.entries(value as Record<string, unknown>)) {
    if (shouldSkipKey(key)) continue;
    walkMetricValue(nested, `${path}.${key}`, out);
  }
}

function shouldSkipKey(key: string) {
  return [
    "annual",
    "quarterly",
    "address",
    "description",
    "logo",
    "notes",
    "values",
    "statements",
    "as_filed",
    "peers",
    "moat",
    "grade",
    "score",
    "components",
  ].includes(key);
}

function shouldSkipPath(path: string, value: unknown) {
  if (typeof value === "string" && value.length > 80) return true;
  if (/(^|\.)(moat|grade|score|components|durability|resilience)(\.|$)/.test(path)) return true;
  return path.endsWith(".cik") || path.endsWith(".website") || path.endsWith(".phone");
}

function getPathValue(source: unknown, path: string): unknown {
  return path.split(".").reduce<unknown>((value, part) => {
    if (value == null || typeof value !== "object") return undefined;
    return (value as Record<string, unknown>)[part];
  }, source);
}

function formatMetricValue(value: unknown, metricDef: MetricDef) {
  if (value == null || (typeof value === "number" && Number.isNaN(value))) return "-";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "string") {
    if (!value.trim()) return "-";
    if (metricDef.kind === "date") return fmtDate(value);
    return value;
  }
  if (typeof value !== "number") return "-";

  switch (metricDef.kind) {
    case "money":
      return fmtMoney(value);
    case "price":
      return fmtMoneyFull(value);
    case "multiple":
      return fmtMultiple(value);
    case "percent":
      return fmtPercent(value);
    case "percentPoints":
      return `${value >= 0 ? "+" : ""}${value.toFixed(2)}%`;
    case "integer":
      return value.toLocaleString("en-US", { maximumFractionDigits: 0 });
    case "date":
      return fmtDate(String(value));
    case "text":
      return String(value);
    case "number":
    default:
      return fmtNumber(value, 2);
  }
}

function isChartableMetric(metricDef: MetricDef) {
  return metricDef.kind !== "date" && metricDef.kind !== "text";
}

function chartNumericValue(value: unknown, metricDef: MetricDef) {
  if (typeof value !== "number" || Number.isNaN(value)) return null;
  if (metricDef.kind === "percent") return value * 100;
  return value;
}

function chartAxisValue(value: number, metricDef: MetricDef) {
  if (!Number.isFinite(value)) return "";
  if (metricDef.kind === "money") return fmtMoney(value);
  if (metricDef.kind === "price") return fmtMoneyFull(value);
  if (metricDef.kind === "multiple") return fmtMultiple(value);
  if (metricDef.kind === "percent" || metricDef.kind === "percentPoints") {
    return `${value.toFixed(Math.abs(value) >= 10 ? 0 : 1)}%`;
  }
  if (Math.abs(value) >= 1_000_000) return fmtNumber(value, 1);
  return fmtNumber(value, Math.abs(value) >= 10 ? 0 : 1);
}

function compareTickersByMetric(
  a: string,
  b: string,
  rows: Record<string, RowState>,
  metricDef: MetricDef,
  direction: "asc" | "desc",
) {
  const av = sortableMetricValue(rows[a], metricDef);
  const bv = sortableMetricValue(rows[b], metricDef);
  if (av == null && bv == null) return a.localeCompare(b);
  if (av == null) return 1;
  if (bv == null) return -1;

  let result = 0;
  if (typeof av === "number" && typeof bv === "number") {
    result = av - bv;
  } else {
    result = String(av).localeCompare(String(bv), undefined, { numeric: true });
  }
  return direction === "asc" ? result : -result;
}

function sortableMetricValue(state: RowState | undefined, metricDef: MetricDef) {
  if (!state || state.status !== "ready") return null;
  const value = getPathValue(state.data, metricDef.path);
  if (value == null) return null;
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  if (metricDef.kind === "date") {
    const time = Date.parse(String(value));
    return Number.isFinite(time) ? time : null;
  }
  const text = String(value).trim();
  return text ? text : null;
}

function shuffleArray<T>(items: T[]) {
  const next = [...items];
  for (let index = next.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(Math.random() * (index + 1));
    [next[index], next[swapIndex]] = [next[swapIndex], next[index]];
  }
  return next;
}

function fallbackMetric(path: string): MetricDef {
  return {
    path,
    label: labelForPath(path),
    section: sectionForPath(path),
    kind: inferKind(path, undefined),
  };
}

function labelForPath(path: string) {
  const parts = path.split(".");
  const key = parts[parts.length - 1];
  return humanizeKey(key);
}

function sectionForPath(path: string) {
  const parts = path.split(".");
  if (parts[0] === "metrics" && parts[1]) return humanizeKey(parts[1]);
  if (parts[0] === "valuation" && parts[1]) return `Valuation: ${humanizeKey(parts[1])}`;
  return humanizeKey(parts[0]);
}

function displayPath(path: string) {
  return path.replace(/^metrics\./, "");
}

function humanizeKey(key: string) {
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (match) => match.toUpperCase())
    .replace(/\bTtm\b/g, "TTM")
    .replace(/\bFcf\b/g, "FCF")
    .replace(/\bEbitda\b/g, "EBITDA")
    .replace(/\bEbit\b/g, "EBIT")
    .replace(/\bRoic\b/g, "ROIC")
    .replace(/\bRoe\b/g, "ROE")
    .replace(/\bRoa\b/g, "ROA")
    .replace(/\bCfo\b/g, "CFO")
    .replace(/\bSbc\b/g, "SBC")
    .replace(/\bNcav\b/g, "NCAV")
    .replace(/\bDps\b/g, "DPS")
    .replace(/\bYoy\b/g, "YoY")
    .replace(/\bPct\b/g, "%");
}

function inferKind(path: string, value: unknown): MetricKind {
  if (typeof value === "string") {
    return path.includes("date") || path.endsWith(".as_of") ? "date" : "text";
  }
  if (path.includes("price") || path.includes("day_") || path.includes("previous_close")) return "price";
  if (
    path.includes("market_cap") ||
    path.includes("enterprise_value") ||
    path.includes("net_cash") ||
    path.includes("revenue") ||
    path.includes("income") ||
    path.includes("debt") ||
    path.includes("assets") ||
    path.includes("equity") ||
    path.includes("cash") ||
    path.includes("capex") ||
    path.includes("buybacks") ||
    path.includes("dividends_paid") ||
    path.includes("fcf") ||
    path.includes("ebitda") ||
    path.includes("ebit")
  ) {
    if (path.includes("margin") || path.includes("yield") || path.includes("_to_")) return "percent";
    return "money";
  }
  if (
    path.includes("margin") ||
    path.includes("yield") ||
    path.includes("roic") ||
    path.includes("roe") ||
    path.includes("roa") ||
    path.includes("_pct") ||
    path.includes("_1y") ||
    path.includes("_2y") ||
    path.includes("_3y") ||
    path.includes("_4y") ||
    path.includes("_5y") ||
    path.endsWith("_yoy")
  ) {
    return "percent";
  }
  if (
    path.includes("ratio") ||
    path.includes("turnover") ||
    path.includes("coverage") ||
    path.includes("p_") ||
    path.includes("ev_") ||
    path.includes("pe_") ||
    path.includes("peg")
  ) {
    return "multiple";
  }
  if (path.includes("year") || path.includes("employees")) return "integer";
  return "number";
}

function statusLabel(state?: RowState) {
  if (!state || state.status === "loading") return "Loading...";
  if (state.status === "error") return "Data unavailable";
  return "";
}
