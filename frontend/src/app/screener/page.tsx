"use client";

import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useRouter, useSearchParams } from "next/navigation";
import { ScreenResultDetail } from "@/components/ScreenResultDetail";
import type { ScreenColumn } from "@/components/ScreenerResultsTable";
import { useScreenerJobs } from "@/lib/screenerJobs";
import type { ScreenerJob } from "@/lib/screenerJobs";
import { listStrategies } from "@/lib/api";
import { IS_DEMO } from "@/lib/demo";
import { abbrevNumber, parseAbbrevNumber } from "@/lib/format";
import {
  INTEGER_METRIC_FIELDS,
  MONEY_METRIC_FIELDS,
  PERCENT_METRIC_FIELDS,
  SCREENER_METRICS,
  searchScreenerMetrics,
} from "@/lib/screenerMetrics";
import { ChevronDown, Layers, Play, Save, Search, SlidersHorizontal, Trash2, X } from "lucide-react";

// One row per metric — each supports an optional min and max bound.
// Windowed rows also expose a year selector (keys: min_<field>/max_<field>
// plus a <field>_years param, where <field> is e.g. "revenue_cagr").
const METRICS = SCREENER_METRICS;

const YEAR_WINDOW_METRIC_FIELDS = new Set(
  METRICS.filter((m) => m.cagr || m.yearWindow).map((m) => m.field),
);

function metricDefaultYears(metric: (typeof METRICS)[number]): number {
  return metric.yearWindow?.defaultYears ?? 3;
}

const MARKETS = [
  { id: "sec", label: "SEC (US filings)", short: "SEC" },
  { id: "otc", label: "US OTC (Yahoo)", short: "OTC" },
  { id: "kr", label: "Korea (Yahoo)", short: "Korea" },
  { id: "jp", label: "Japan (Yahoo)", short: "Japan" },
  { id: "ca", label: "Canada (Yahoo)", short: "Canada" },
  { id: "eu", label: "Europe (Yahoo)", short: "Europe" },
  { id: "hk", label: "Hong Kong (Yahoo)", short: "HK" },
  { id: "sg", label: "Singapore (Yahoo)", short: "Singapore" },
  { id: "in", label: "India (Yahoo)", short: "India" },
  { id: "br", label: "Brazil (Yahoo)", short: "Brazil" },
  { id: "mx", label: "Mexico (Yahoo)", short: "Mexico" },
  { id: "id", label: "Indonesia (Yahoo)", short: "Indonesia" },
  { id: "my", label: "Malaysia (Yahoo)", short: "Malaysia" },
] as const;

const MARKET_IDS = new Set<string>(MARKETS.map((m) => m.id));
// Region groupings — placeholders for now (data not yet wired); shown disabled.
const REGION_PLACEHOLDERS = [
  { id: "europe", label: "Europe" },
  { id: "asia", label: "Asia" },
  { id: "middle_east", label: "Middle East" },
] as const;
const STRATEGY_PRIORITY = [
  "charlie_quality",
  "li_lu_compounder",
  "net_net",
  "quality_compounder",
  "magic_formula",
  "deep_value",
  "buffett_moat",
  "lynch_gamp",
];
type StrategyOption = {
  slug: string;
  name: string;
  description?: string;
  filters: Array<{ field: string; cmp: string; threshold: number; label?: string }>;
};

/** A user-saved custom screen: the full filter config, kept locally. */
type SavedScreenDef = {
  id: string;
  name: string;
  overrides: Record<string, number | "">;
  cagrYears: Record<string, number>;
  countries: string[];
};

const SAVED_SCREENS_KEY = "valueline:saved-screen-defs";
const PICKED_SCREENS_KEY = "valueline:picked-screens";

const PERCENT_FIELDS = PERCENT_METRIC_FIELDS;

/** PEG, EV/EBIT — small step for inputs */
const DECIMAL_FIELDS = new Set(["peg", "price_to_sma200"]);
/** Count-style fields: non-negative integers only (no decimals, no %). */
const INTEGER_FIELDS = INTEGER_METRIC_FIELDS;

/** Columns for the results list: exactly the metrics the screen filtered on. */
function screenColumnForField(field: string): ScreenColumn {
  const metric = METRICS.find((item) => item.field === field);
  return {
    key: field,
    label: metric?.label ?? field,
    kind:
      metric?.kind === "money"
        ? "money"
        : metric?.kind === "percent"
          ? "pct"
          : metric?.kind === "count"
            ? "count"
            : "num",
  };
}

function screenColumnsFromParams(
  params: Record<string, any> | undefined,
): ScreenColumn[] {
  const cols: ScreenColumn[] = [];
  const seen = new Set<string>();
  for (const k of Object.keys(params || {})) {
    const m = /^(min|max)_(.+)$/.exec(k);
    if (!m) continue;
    const field = m[2];
    const metric = METRICS.find((mm) => mm.field === field);
    if (metric?.cagr || metric?.yearWindow) {
      const yrs = Number(params?.[`${field}_years`] ?? metricDefaultYears(metric));
      const key = `${field}_${yrs}`;
      if (seen.has(key)) continue;
      seen.add(key);
      cols.push({ key, label: `${metric.label} ${yrs}y`, kind: "pct" });
      continue;
    }
    if (seen.has(field)) continue;
    seen.add(field);
    const col = screenColumnForField(field);
    if (!metric) {
      col.kind = MONEY_METRIC_FIELDS.has(field) ? "money" : PERCENT_FIELDS.has(field) ? "pct" : "num";
    }
    cols.push(col);
  }
  return cols;
}

function screenColumnsForRun(
  params: Record<string, any> | undefined,
  strategy?: StrategyOption,
): ScreenColumn[] {
  const columns = [
    ...(strategy?.filters.map((filter) => screenColumnForField(filter.field)) ?? []),
    ...screenColumnsFromParams(params),
  ];
  const seen = new Set<string>();
  return columns.filter((column) => {
    if (seen.has(column.key)) return false;
    seen.add(column.key);
    return true;
  });
}


export default function ScreenerPage() {
  return (
    <Suspense fallback={<div className="py-12 text-center text-[var(--text-dim)]">Loading…</div>}>
      <ScreenerInner />
    </Suspense>
  );
}

function ScreenerInner() {
  const router = useRouter();
  const sp = useSearchParams();
  const strategy = (sp.get("strategy") || "").trim();

  const [countries, setCountries] = useState<string[]>(() => {
    const parsed = (sp.get("country") || "sec")
      .toLowerCase()
      .split(",")
      .map((s) => s.trim())
      .filter((s) => MARKET_IDS.has(s));
    return parsed.length ? Array.from(new Set(parsed)) : ["sec"];
  });
  const [overrides, setOverrides] = useState<Record<string, number | "">>({});
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [filterSearch, setFilterSearch] = useState("");
  const filtersRef = useRef<HTMLDivElement>(null);
  const [strategyOpen, setStrategyOpen] = useState(false);
  const strategyRef = useRef<HTMLDivElement>(null);
  const [cagrYears, setCagrYears] = useState<Record<string, number>>({});
  const [countryOpen, setCountryOpen] = useState(false);
  const [strategies, setStrategies] = useState<StrategyOption[]>([]);
  // Strategy slugs the user has removed from their saved-screens list (local).
  const [hiddenStrategies, setHiddenStrategies] = useState<string[]>([]);
  // User-saved custom screens (local): full filter configs they named + kept.
  const [savedScreens, setSavedScreens] = useState<SavedScreenDef[]>([]);
  // Saved screens picked to run (keys: "strat:<slug>" or "saved:<id>"). Clicking
  // a row in the dropdown toggles membership; "Run screen" runs all picked.
  const [pickedScreens, setPickedScreens] = useState<string[]>([]);
  const { jobs, activeJobId, startJob, setActiveJob, removeJob, clearFinished } = useScreenerJobs();
  const activeJob = jobs.find((job) => job.id === activeJobId) ?? jobs[0] ?? null;
  const runningCount = jobs.filter((job) => job.status === "running").length;
  const marketShort =
    countries.length === 1
      ? MARKETS.find((m) => m.id === countries[0])?.short ?? countries[0]
      : `${countries.length} markets`;
  const selectedStrategy = strategies.find((s) => s.slug === strategy) ?? null;
  const activeJobStrategy = activeJob?.params.strategy
    ? strategies.find((item) => item.slug === String(activeJob.params.strategy))
    : undefined;

  const syncCountriesUrl = (final: string[]) => {
    const q = new URLSearchParams();
    q.set("country", final.join(","));
    if (strategy) q.set("strategy", strategy);
    router.replace(`/screener?${q.toString()}`);
  };

  const toggleCountry = (id: string) => {
    setCountries((prev) => {
      const next = prev.includes(id) ? prev.filter((c) => c !== id) : [...prev, id];
      const ordered = MARKETS.filter((m) => next.includes(m.id)).map((m) => m.id);
      const final = ordered.length ? ordered : prev; // keep at least one market
      syncCountriesUrl(final);
      return final;
    });
  };

  const allMarketsSelected = MARKETS.every((m) => countries.includes(m.id));
  const toggleAllCountries = () => {
    setCountries(() => {
      const final = allMarketsSelected ? ["sec"] : MARKETS.map((m) => m.id);
      syncCountriesUrl(final);
      return final;
    });
  };

  useEffect(() => {
    let cancelled = false;
    listStrategies()
      .then((res) => {
        if (cancelled) return;
        const opts = (res.strategies || [])
          .map((s) => ({
            slug: String(s.slug || ""),
            name: String(s.name || s.slug || ""),
            description: s.description ? String(s.description) : undefined,
            filters: Array.isArray(s.filters)
              ? s.filters
                  .map((f: any) => ({
                    field: String(f?.field || ""),
                    cmp: String(f?.cmp || ""),
                    threshold: Number(f?.threshold),
                    label: f?.label ? String(f.label) : undefined,
                  }))
                  .filter((f: { field: string; cmp: string; threshold: number }) => {
                    return f.field && f.cmp && Number.isFinite(f.threshold);
                  })
              : [],
          }))
          .filter((s) => s.slug);
        setStrategies(opts);
      })
      .catch(() => {
        if (!cancelled) setStrategies([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!filtersOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFiltersOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [filtersOpen]);

  useEffect(() => {
    if (!strategyOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setStrategyOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [strategyOpen]);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem("valueline:hidden-strategies");
      if (raw) setHiddenStrategies(JSON.parse(raw));
      const saved = window.localStorage.getItem(SAVED_SCREENS_KEY);
      if (saved) setSavedScreens(JSON.parse(saved));
      const picked = window.localStorage.getItem(PICKED_SCREENS_KEY);
      if (picked) setPickedScreens(JSON.parse(picked));
    } catch {
      /* ignore */
    }
  }, []);

  const writePicks = (updater: (prev: string[]) => string[]) =>
    setPickedScreens((prev) => {
      const next = updater(prev);
      try {
        window.localStorage.setItem(PICKED_SCREENS_KEY, JSON.stringify(next));
      } catch {
        /* ignore */
      }
      return next;
    });
  const isPicked = (key: string) => pickedScreens.includes(key);
  const togglePick = (key: string) =>
    writePicks((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
  const unpick = (key: string) => writePicks((prev) => prev.filter((k) => k !== key));

  const persistSavedScreens = (next: SavedScreenDef[]) => {
    setSavedScreens(next);
    try {
      window.localStorage.setItem(SAVED_SCREENS_KEY, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  };

  const saveCurrentScreen = () => {
    const cleaned: Record<string, number | ""> = {};
    for (const [k, v] of Object.entries(overrides)) {
      if (v !== "" && v != null && Number.isFinite(Number(v))) cleaned[k] = v;
    }
    if (Object.keys(cleaned).length === 0) {
      window.alert("Set at least one filter before saving a screen.");
      return;
    }
    const name = window.prompt("Name this screen:")?.trim();
    if (!name) return;
    const def: SavedScreenDef = {
      id: `scr_${Date.now().toString(36)}`,
      name,
      overrides: cleaned,
      cagrYears: { ...cagrYears },
      countries: [...countries],
    };
    persistSavedScreens([def, ...savedScreens]);
  };

  const removeSavedScreen = (id: string) => {
    persistSavedScreens(savedScreens.filter((s) => s.id !== id));
    unpick(`saved:${id}`);
  };

  // Build the run params for a saved custom screen (mirrors run()).
  const paramsForSavedScreen = (def: SavedScreenDef): Record<string, any> => {
    const params: Record<string, any> = {
      limit: 12000,
      country: (def.countries?.length ? def.countries : countries).join(","),
    };
    for (const [k, v] of Object.entries(def.overrides)) {
      if (v !== "" && v != null && Number.isFinite(Number(v))) params[k] = v;
    }
    for (const field of YEAR_WINDOW_METRIC_FIELDS) {
      if (
        (def.overrides[`min_${field}`] != null && def.overrides[`min_${field}`] !== "") ||
        (def.overrides[`max_${field}`] != null && def.overrides[`max_${field}`] !== "")
      ) {
        const metric = METRICS.find((item) => item.field === field);
        params[`${field}_years`] =
          def.cagrYears?.[field] ?? (metric ? metricDefaultYears(metric) : 3);
      }
    }
    return params;
  };

  const hideStrategy = (slug: string) => {
    setHiddenStrategies((prev) => {
      const next = prev.includes(slug) ? prev : [...prev, slug];
      try {
        window.localStorage.setItem("valueline:hidden-strategies", JSON.stringify(next));
      } catch {
        /* ignore */
      }
      return next;
    });
    unpick(`strat:${slug}`);
    // Deselecting a hidden strategy falls back to the Custom screen.
    if (strategy === slug) pushScreenerUrl({ strategy: "" });
  };

  const restoreStrategies = () => {
    setHiddenStrategies([]);
    try {
      window.localStorage.removeItem("valueline:hidden-strategies");
    } catch {
      /* ignore */
    }
  };

  const orderedStrategies = useMemo(() => {
    const rank = new Map(STRATEGY_PRIORITY.map((slug, i) => [slug, i]));
    const hidden = new Set(hiddenStrategies);
    return [...strategies]
      .filter((s) => !hidden.has(s.slug))
      .sort((a, b) => {
        const ra = rank.has(a.slug) ? (rank.get(a.slug) as number) : 10_000;
        const rb = rank.has(b.slug) ? (rank.get(b.slug) as number) : 10_000;
        if (ra !== rb) return ra - rb;
        return a.name.localeCompare(b.name);
      });
  }, [strategies, hiddenStrategies]);

  useEffect(() => {
    if (!strategy) {
      setOverrides({});
      setCagrYears({});
      return;
    }
    if (!selectedStrategy) return;
    const next: Record<string, number | ""> = {};
    const years: Record<string, number> = {};
    for (const f of selectedStrategy.filters) {
      const bound = f.cmp === ">=" || f.cmp === ">" ? "min" : "max";
      // CAGR preset fields look like "revenue_3y" / "eps_5y" → window-selector model.
      const cagrMatch = /^(revenue|eps|fcf|ebitda)_(\d+)y$/.exec(f.field);
      if (cagrMatch) {
        const metricField = `${cagrMatch[1]}_cagr`;
        years[metricField] = Number(cagrMatch[2]);
        next[`${bound}_${metricField}`] = f.threshold;
        continue;
      }
      next[`${bound}_${f.field}`] = f.threshold;
    }
    setOverrides(next);
    setCagrYears(years);
  }, [strategy, selectedStrategy]);

  const pushScreenerUrl = (next: { country?: string; strategy?: string }) => {
    const q = new URLSearchParams();
    q.set("country", next.country ?? countries.join(","));
    const nextStrategy = next.strategy ?? strategy;
    if (nextStrategy) q.set("strategy", nextStrategy);
    router.push(`/screener?${q.toString()}`);
  };

  // Build the params for the manually-built filter set (no saved screen picked).
  const manualRunParams = () => {
    const params: Record<string, any> = { limit: 12000, country: countries.join(",") };
    for (const [k, v] of Object.entries(overrides)) {
      if (v !== "" && v != null && Number.isFinite(Number(v))) params[k] = v;
    }
    for (const field of YEAR_WINDOW_METRIC_FIELDS) {
      if (
        (overrides[`min_${field}`] != null && overrides[`min_${field}`] !== "") ||
        (overrides[`max_${field}`] != null && overrides[`max_${field}`] !== "")
      ) {
        const metric = METRICS.find((item) => item.field === field);
        params[`${field}_years`] =
          cagrYears[field] ?? (metric ? metricDefaultYears(metric) : 3);
      }
    }
    return params;
  };

  // "Run screen": if any saved screens are picked, run each of them; otherwise
  // run the manually-built filter set. Each run streams into the list below.
  const run = () => {
    const country = countries.join(",");
    if (pickedScreens.length > 0) {
      for (const key of pickedScreens) {
        if (key.startsWith("strat:")) {
          const slug = key.slice(6);
          const s = strategies.find((x) => x.slug === slug);
          startJob(`${s?.name ?? slug} · ${marketShort}`, { limit: 12000, country, strategy: slug });
        } else if (key.startsWith("saved:")) {
          const def = savedScreens.find((d) => d.id === key.slice(6));
          if (def) startJob(`${def.name} · custom`, paramsForSavedScreen(def));
        }
      }
      return;
    }
    startJob(`Custom ratio screen · ${marketShort}`, manualRunParams());
  };

  const activeFilterCount = Object.values(overrides).filter(
    (v) => v !== "" && v != null && Number.isFinite(Number(v)),
  ).length;
  const isFilled = (key: string) => {
    const v = overrides[key];
    return v !== "" && v != null && Number.isFinite(Number(v));
  };
  const visibleMetrics = useMemo(() => searchScreenerMetrics(filterSearch), [filterSearch]);

  return (
    <div className="space-y-6 animate-rise">
      <div>
        <h1 className="display text-4xl leading-[1.05] md:text-5xl">
          Screen and filter the market
        </h1>
        {IS_DEMO ? (
          <p className="mt-4 text-sm text-[var(--text-dim)]">
            Live snapshot: pick one or more saved strategies below and press Run screen to replay its
            recorded US (SEC) results. Custom filters and other markets need the live backend.
          </p>
        ) : null}
        <div className="hairline mt-8" />
      </div>

      {/* ---- Builder ---- */}
      <div className="card overflow-hidden">
        {/* Step 1 — Strategy */}
        <div className="border-b border-[var(--border)] px-4 py-7 sm:px-5 sm:py-9">
          <SectionLabel step={1}>
            Saved strategies
            <span className="ml-1.5 normal-case tracking-normal text-[var(--text-fade)]">— optional</span>
          </SectionLabel>
          <div className="relative mt-3" ref={strategyRef}>
            <button
              type="button"
              onClick={() => setStrategyOpen((v) => !v)}
              className="flex w-full items-center justify-between gap-3 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3.5 py-2.5 text-left transition-colors hover:border-[var(--border-strong)]"
            >
              <span className="flex min-w-0 items-center gap-2.5">
                <Layers className="h-4 w-4 shrink-0 text-[var(--text-fade)]" />
                <span className="truncate text-sm text-white">
                  {pickedScreens.length > 0
                    ? `${pickedScreens.length} screen${pickedScreens.length === 1 ? "" : "s"} selected`
                    : "Custom"}
                </span>
              </span>
              <ChevronDown
                className={`h-4 w-4 shrink-0 text-[var(--text-fade)] transition-transform duration-200 ${
                  strategyOpen ? "rotate-180" : ""
                }`}
              />
            </button>

            <DropdownOverlay
              open={strategyOpen}
              onClose={() => setStrategyOpen(false)}
              title="Saved strategies"
            >
              <button
                onClick={() => {
                  writePicks(() => []); // clear selection → Run screen uses manual filters
                  setStrategyOpen(false);
                }}
                className={`flex w-full flex-col gap-0.5 rounded-md px-3 py-2.5 text-left transition-colors ${
                  pickedScreens.length === 0 ? "bg-brand-500/10" : "hover:bg-white/[0.03]"
                }`}
              >
                <span className="text-sm font-medium text-white">Custom</span>
                <span className="text-xs text-[var(--text-dim)]">
                  Clear selection and build a screen from your own filter thresholds.
                </span>
              </button>
              {savedScreens.length > 0 && (
                <>
                  <div className="my-1.5 h-px bg-[var(--border)]" />
                  <div className="px-3 pb-1 pt-0.5 mono text-[10px] uppercase tracking-[0.14em] text-[var(--text-fade)]">
                    Your saved screens
                  </div>
                  {savedScreens.map((def) => {
                    const filterLabels = paramsToFilters(paramsForSavedScreen(def));
                    return (
                      <div
                        key={def.id}
                        className={`group flex items-start gap-2 rounded-md px-1.5 transition-colors ${
                          isPicked(`saved:${def.id}`)
                            ? "bg-brand-500/15"
                            : "hover:bg-white/[0.03]"
                        }`}
                      >
                        <button
                          onClick={() => togglePick(`saved:${def.id}`)}
                          title={isPicked(`saved:${def.id}`) ? "Click to unselect" : "Click to select for Run screen"}
                          className="flex min-w-0 flex-1 items-start justify-between gap-3 px-1.5 py-2.5 text-left"
                        >
                          <span className="flex min-w-0 flex-col gap-1">
                            <span
                              className={`truncate text-sm font-medium ${
                                isPicked(`saved:${def.id}`) ? "text-brand-100" : "text-white"
                              }`}
                            >
                              {def.name}
                            </span>
                            <span className="flex flex-wrap gap-1">
                              {filterLabels.map((filter) => (
                                <span
                                  key={filter}
                                  className="rounded border border-[var(--border)] bg-black/15 px-1.5 py-0.5 text-[10px] text-[var(--text-dim)]"
                                >
                                  {filter}
                                </span>
                              ))}
                            </span>
                          </span>
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            if (window.confirm(`Permanently delete the saved screen "${def.name}"? This cannot be undone.`)) {
                              removeSavedScreen(def.id);
                            }
                          }}
                          title={`Delete ${def.name}`}
                          aria-label={`Delete ${def.name}`}
                          className="mt-2 shrink-0 rounded p-1 text-[var(--text-fade)] opacity-0 transition-opacity hover:text-red-400 group-hover:opacity-100"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    );
                  })}
                </>
              )}
              <div className="my-1.5 h-px bg-[var(--border)]" />
              {orderedStrategies.map((s) => (
                <div
                  key={s.slug}
                  className={`group flex items-start gap-2 rounded-md px-1.5 transition-colors ${
                    isPicked(`strat:${s.slug}`) ? "bg-brand-500/15" : "hover:bg-white/[0.03]"
                  }`}
                >
                  <button
                    onClick={() => togglePick(`strat:${s.slug}`)}
                    title={isPicked(`strat:${s.slug}`) ? "Click to unselect" : "Click to select for Run screen"}
                    className="flex min-w-0 flex-1 items-start justify-between gap-3 px-1.5 py-2.5 text-left"
                  >
                    <span className="flex min-w-0 flex-col gap-1">
                      <span
                        className={`text-sm font-medium ${
                          isPicked(`strat:${s.slug}`) ? "text-brand-100" : "text-white"
                        }`}
                      >
                        {s.name}
                      </span>
                      <span className="text-xs text-[var(--text-dim)]">
                        {s.description || `${s.filters.length} preset filters`}
                      </span>
                      <span className="flex flex-wrap gap-1">
                        {strategyFilterLabels(s).map((filter) => (
                          <span
                            key={filter}
                            className="rounded border border-[var(--border)] bg-black/15 px-1.5 py-0.5 text-[10px] text-[var(--text-dim)]"
                          >
                            {filter}
                          </span>
                        ))}
                      </span>
                    </span>
                    <span className="mt-0.5 shrink-0 rounded-md border border-[var(--border)] px-2 py-0.5 text-[10px] uppercase tracking-[0.12em] text-[var(--text-fade)]">
                      {s.filters.length}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (window.confirm(`Remove the screen "${s.name}" from your saved screens? You can restore it later.`)) {
                        hideStrategy(s.slug);
                      }
                    }}
                    title={`Delete ${s.name}`}
                    aria-label={`Delete ${s.name}`}
                    className="mt-2 shrink-0 rounded p-1 text-[var(--text-fade)] opacity-0 transition-opacity hover:text-red-400 group-hover:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
              {hiddenStrategies.length > 0 && (
                <button
                  type="button"
                  onClick={restoreStrategies}
                  className="mt-1.5 flex w-full items-center justify-center gap-1.5 rounded-md border border-dashed border-[var(--border)] px-3 py-2 text-xs text-[var(--text-dim)] transition-colors hover:text-white"
                >
                  Restore {hiddenStrategies.length} removed{" "}
                  {hiddenStrategies.length === 1 ? "screen" : "screens"}
                </button>
              )}
            </DropdownOverlay>
          </div>
          {pickedScreens.length > 0 && (
            <div className="mt-2.5 space-y-1.5">
              <span className="mono text-[10px] uppercase tracking-[0.14em] text-[var(--text-fade)]">
                Selected
              </span>
              <div className="flex flex-wrap gap-1.5">
                {pickedScreens.map((key) => {
                  const pickedStrategy = key.startsWith("strat:")
                    ? strategies.find((s) => s.slug === key.slice(6))
                    : undefined;
                  const pickedSaved = key.startsWith("saved:")
                    ? savedScreens.find((d) => d.id === key.slice(6))
                    : undefined;
                  const label = pickedStrategy?.name ?? pickedSaved?.name ?? key.replace(/^\w+:/, "");
                  const filterLabels = pickedStrategy
                    ? strategyFilterLabels(pickedStrategy)
                    : pickedSaved
                      ? paramsToFilters(paramsForSavedScreen(pickedSaved))
                      : [];
                  return (
                    <div
                      key={key}
                      className="rounded-lg border border-brand-500/40 bg-brand-500/10 px-2.5 py-2 text-[11px]"
                    >
                      <div className="flex items-center justify-between gap-3 text-brand-100">
                        <span className="font-medium">{label}</span>
                        <button
                          type="button"
                          onClick={() => unpick(key)}
                          aria-label={`Unselect ${label}`}
                          className="text-brand-200/70 hover:text-white"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                      <div className="mt-1 flex flex-wrap gap-1">
                        {filterLabels.map((filter) => (
                          <span
                            key={filter}
                            className="rounded border border-brand-500/25 bg-black/10 px-1.5 py-0.5 text-[10px] text-brand-100/80"
                          >
                            {filter}
                          </span>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Step 2 — Filters */}
        <div className="px-4 py-7 sm:px-5 sm:py-9">
          <div className="flex items-center justify-between gap-3">
            <SectionLabel step={2}>Filters</SectionLabel>
            {activeFilterCount > 0 && (
              <button
                type="button"
                onClick={() => setOverrides({})}
                className="text-xs text-[var(--text-fade)] transition-colors hover:text-white"
              >
                Clear all
              </button>
            )}
          </div>
          <div className="relative mt-3" ref={filtersRef}>
            <button
              type="button"
              onClick={() => setFiltersOpen((v) => !v)}
              className="flex w-full items-center justify-between gap-3 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3.5 py-2.5 text-left transition-colors hover:border-[var(--border-strong)]"
            >
              <span className="flex items-center gap-2.5 text-sm text-white">
                <SlidersHorizontal className="h-4 w-4 text-[var(--text-fade)]" />
                {activeFilterCount > 0 ? (
                  <>
                    {activeFilterCount} filter{activeFilterCount === 1 ? "" : "s"} active
                  </>
                ) : (
                  <span className="text-[var(--text-dim)]">Add filters</span>
                )}
              </span>
              <ChevronDown
                className={`h-4 w-4 text-[var(--text-fade)] transition-transform duration-200 ${
                  filtersOpen ? "rotate-180" : ""
                }`}
              />
            </button>

            <DropdownOverlay open={filtersOpen} onClose={() => setFiltersOpen(false)} title="Filters">
              <div className="space-y-1.5">
                <div className="sticky top-0 z-10 -mx-1 mb-2 bg-[var(--bg-elev)] px-1 pb-2">
                  <label className="flex items-center gap-2 rounded-lg border border-[var(--border)] bg-black/20 px-3 py-2 focus-within:border-brand-500">
                    <Search className="h-4 w-4 shrink-0 text-[var(--text-fade)]" />
                    <input
                      type="search"
                      value={filterSearch}
                      onChange={(e) => setFilterSearch(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key !== "Enter" || visibleMetrics.length === 0) return;
                        e.preventDefault();
                        document.getElementById(`filter-min-${visibleMetrics[0].field}`)?.focus();
                      }}
                      placeholder="Search filters: revenue, debt, EV/FCF…"
                      aria-label="Search available screener filters"
                      aria-autocomplete="list"
                      className="w-full bg-transparent text-sm text-white outline-none placeholder:text-[var(--text-fade)]"
                    />
                    {filterSearch && (
                      <button
                        type="button"
                        onClick={() => setFilterSearch("")}
                        className="rounded p-0.5 text-[var(--text-fade)] hover:text-white"
                        aria-label="Clear filter search"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </label>
                  <p className="mt-1 px-1 text-[10px] text-[var(--text-fade)]">
                    {visibleMetrics.length} matching filter{visibleMetrics.length === 1 ? "" : "s"}.
                    Press Enter to jump to the first match.
                  </p>
                </div>
                {/* Country (drives the data universe; multi-select scans each market) */}
                <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] p-2.5">
                  <button
                    type="button"
                    onClick={() => setCountryOpen((v) => !v)}
                    className="flex w-full items-center justify-between gap-3 text-left"
                  >
                    <span className="flex min-w-0 items-center gap-2.5">
                      <span className="text-sm text-white sm:w-40 sm:shrink-0">Country</span>
                      <span className="truncate text-xs text-[var(--text-dim)]">
                        {allMarketsSelected
                          ? "All markets (world)"
                          : MARKETS.filter((m) => countries.includes(m.id))
                              .map((m) => m.short)
                              .join(", ")}
                      </span>
                    </span>
                    <ChevronDown
                      className={`h-4 w-4 shrink-0 text-[var(--text-fade)] transition-transform duration-200 ${
                        countryOpen ? "rotate-180" : ""
                      }`}
                    />
                  </button>
                  {countryOpen && (
                    <div className="mt-2.5 flex max-h-[160px] flex-wrap gap-1.5 overflow-y-auto border-t border-[var(--border)] pr-1 pt-2.5">
                      <button
                        type="button"
                        onClick={toggleAllCountries}
                        className={`rounded-full border px-2.5 py-1 text-xs transition-colors ${
                          allMarketsSelected
                            ? "border-brand-500 bg-brand-500/15 text-brand-100"
                            : "border-[var(--border)] bg-black/20 text-[var(--text-dim)] hover:text-white hover:border-[var(--border-strong)]"
                        }`}
                      >
                        All (world)
                      </button>
                      {MARKETS.map((m) => {
                        const on = countries.includes(m.id);
                        return (
                          <button
                            key={m.id}
                            type="button"
                            onClick={() => toggleCountry(m.id)}
                            className={`rounded-full border px-2.5 py-1 text-xs transition-colors ${
                              on
                                ? "border-brand-500 bg-brand-500/15 text-brand-100"
                                : "border-[var(--border)] bg-black/20 text-[var(--text-dim)] hover:text-white hover:border-[var(--border-strong)]"
                            }`}
                          >
                            {m.label}
                          </button>
                        );
                      })}
                      {REGION_PLACEHOLDERS.map((r) => (
                        <button
                          key={r.id}
                          type="button"
                          disabled
                          title="Coming soon"
                          className="cursor-not-allowed rounded-full border border-dashed border-[var(--border)] bg-black/10 px-2.5 py-1 text-xs text-[var(--text-fade)] opacity-60"
                        >
                          {r.label} · soon
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                {visibleMetrics.map((m) => {
                  const isPct = PERCENT_FIELDS.has(m.field) || !!m.cagr || !!m.yearWindow;
                  const isInt = INTEGER_FIELDS.has(m.field);
                  const isMoney = MONEY_METRIC_FIELDS.has(m.field);
                  const isDecimal = DECIMAL_FIELDS.has(m.field);
                  // Percents are entered as whole numbers (20 = 20%) and stored as decimals.
                  const step = isPct || isInt ? 1 : isDecimal ? 0.05 : 0.1;
                  const minKey = `min_${m.field}`;
                  const maxKey = `max_${m.field}`;
                  const toDisplay = (v: number | "" | undefined) =>
                    v === undefined || v === "" ? "" : isPct ? Math.round(Number(v) * 100) : v;
                  const writeVal = (key: string, raw: string) =>
                    setOverrides((s) => ({
                      ...s,
                      [key]:
                        raw === ""
                          ? ""
                          : isPct
                            ? Math.trunc(Number(raw)) / 100
                            : isInt
                              ? Math.max(0, Math.trunc(Number(raw)))
                              : Number(raw),
                    }));
                  const filled = isFilled(minKey) || isFilled(maxKey);
                  return (
                    <div
                      key={m.field}
                      className={`flex flex-col gap-2 rounded-lg border p-2.5 transition-colors sm:flex-row sm:items-center sm:justify-between sm:gap-3 ${
                        filled
                          ? "border-brand-500/45 bg-brand-500/5"
                          : "border-[var(--border)] bg-[var(--bg-elev)]"
                      }`}
                    >
                      <div className="flex items-center gap-2 text-sm text-white sm:w-44 sm:shrink-0">
                        <span>{m.label}</span>
                        {(m.cagr || m.yearWindow) && (
                          <select
                            value={cagrYears[m.field] ?? metricDefaultYears(m)}
                            onChange={(e) =>
                              setCagrYears((s) => ({ ...s, [m.field]: Number(e.target.value) }))
                            }
                            className="rounded-md border border-[var(--border)] bg-black/20 px-1.5 py-0.5 text-xs text-white outline-none focus:border-brand-500"
                            aria-label={`${m.label} window in years`}
                          >
                            {Array.from(
                              { length: m.yearWindow?.maxYears ?? 10 },
                              (_, i) => i + 1,
                            ).map((y) => (
                              <option key={y} value={y}>
                                {y}y
                              </option>
                            ))}
                          </select>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        {isMoney ? (
                          <MoneyInput
                            id={`filter-min-${m.field}`}
                            value={overrides[minKey]}
                            onChange={(v) => setOverrides((s) => ({ ...s, [minKey]: v }))}
                            placeholder="Min"
                            className="tnum w-full rounded-md border border-[var(--border)] bg-black/20 px-2.5 py-1.5 text-sm outline-none focus:border-brand-500"
                          />
                        ) : (
                          <input
                            id={`filter-min-${m.field}`}
                            type="number"
                            step={step}
                            min={isInt ? 0 : undefined}
                            value={toDisplay(overrides[minKey])}
                            onChange={(e) => writeVal(minKey, e.target.value)}
                            placeholder="Min"
                            className="tnum w-full rounded-md border border-[var(--border)] bg-black/20 px-2.5 py-1.5 text-sm outline-none focus:border-brand-500"
                          />
                        )}
                        <span className="text-[var(--text-fade)]">–</span>
                        {isMoney ? (
                          <MoneyInput
                            value={overrides[maxKey]}
                            onChange={(v) => setOverrides((s) => ({ ...s, [maxKey]: v }))}
                            placeholder="Max"
                            className="tnum w-full rounded-md border border-[var(--border)] bg-black/20 px-2.5 py-1.5 text-sm outline-none focus:border-brand-500"
                          />
                        ) : (
                          <input
                            type="number"
                            step={step}
                            min={isInt ? 0 : undefined}
                            value={toDisplay(overrides[maxKey])}
                            onChange={(e) => writeVal(maxKey, e.target.value)}
                            placeholder="Max"
                            className="tnum w-full rounded-md border border-[var(--border)] bg-black/20 px-2.5 py-1.5 text-sm outline-none focus:border-brand-500"
                          />
                        )}
                        <span
                          className={`w-3 shrink-0 text-center text-xs ${
                            isPct ? "text-[var(--text-fade)]" : "text-transparent"
                          }`}
                        >
                          %
                        </span>
                        <input
                          type="checkbox"
                          checked={filled}
                          onChange={() =>
                            setOverrides((s) => ({ ...s, [minKey]: "", [maxKey]: "" }))
                          }
                          disabled={!filled}
                          title={filled ? "Clear this filter" : "Set a min or max to enable"}
                          aria-label={`Toggle ${m.label} filter`}
                          className="h-4 w-4 shrink-0 accent-brand-500 disabled:opacity-40"
                        />
                      </div>
                    </div>
                  );
                })}
                {visibleMetrics.length === 0 && (
                  <div className="rounded-lg border border-dashed border-[var(--border)] px-3 py-8 text-center text-sm text-[var(--text-dim)]">
                    No available filter matches “{filterSearch}”.
                  </div>
                )}
              </div>
            </DropdownOverlay>
          </div>
          {(activeFilterCount > 0 || countries.length > 0) && (
            <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
              <span className="mono text-[10px] uppercase tracking-[0.14em] text-[var(--text-fade)]">
                Selected
              </span>
              {(allMarketsSelected
                ? [{ id: "all", label: "All markets" }]
                : MARKETS.filter((m) => countries.includes(m.id))
              ).map((m) => (
                <span
                  key={`country-${m.id}`}
                  className="rounded-full border border-[var(--border-strong)] bg-[var(--bg-elev-2)] px-2.5 py-1 text-[11px] text-white"
                >
                  {m.label}
                </span>
              ))}
              {METRICS.flatMap((m) => {
                const minKey = `min_${m.field}`;
                const maxKey = `max_${m.field}`;
                const isPct = PERCENT_FIELDS.has(m.field) || !!m.cagr || !!m.yearWindow;
                const isMoney = MONEY_METRIC_FIELDS.has(m.field);
                const label =
                  m.cagr || m.yearWindow
                    ? `${m.label} ${cagrYears[m.field] ?? metricDefaultYears(m)}y`
                    : m.label;
                const fmt = (v: number | "" | undefined) =>
                  isPct ? `${Math.round(Number(v) * 100)}%` : isMoney ? abbrevNumber(Number(v)) : `${v}`;
                const chips: React.ReactNode[] = [];
                if (isFilled(minKey)) {
                  chips.push(
                    <span
                      key={minKey}
                      className="rounded-full border border-brand-500/40 bg-brand-500/10 px-2.5 py-1 text-[11px] text-brand-100"
                    >
                      {`${label} ≥ ${fmt(overrides[minKey])}`}
                    </span>,
                  );
                }
                if (isFilled(maxKey)) {
                  chips.push(
                    <span
                      key={maxKey}
                      className="rounded-full border border-brand-500/40 bg-brand-500/10 px-2.5 py-1 text-[11px] text-brand-100"
                    >
                      {`${label} ≤ ${fmt(overrides[maxKey])}`}
                    </span>,
                  );
                }
                return chips;
              })}
            </div>
          )}
        </div>

        {/* Run footer */}
        <div className="flex flex-col gap-3 border-t border-[var(--border)] bg-[var(--bg-elev)] p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={saveCurrentScreen}
              title="Save the current filters as a reusable screen"
              className="inline-flex items-center justify-center gap-2 rounded-lg border border-[var(--border)] px-4 py-2.5 text-sm font-medium text-[var(--text-dim)] transition-colors hover:border-[var(--border-strong)] hover:text-white"
            >
              <Save className="h-4 w-4" />
              Save screen
            </button>
            {pickedScreens.length > 0 && (
              <span className="text-xs text-[var(--text-dim)]">
                {pickedScreens.length} saved screen{pickedScreens.length === 1 ? "" : "s"} selected
              </span>
            )}
          </div>
          <button
            onClick={run}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-brand-600 px-6 py-2.5 text-sm font-medium text-white transition-colors hover:bg-brand-500"
          >
            <Play className="h-4 w-4" />
            {pickedScreens.length > 0
              ? `Run ${pickedScreens.length} screen${pickedScreens.length === 1 ? "" : "s"}`
              : "Run screen"}
            <span className="text-brand-200/80">· {marketShort}</span>
          </button>
        </div>
      </div>

      {/* ---- Results ---- */}
      {jobs.length > 0 ? (
        <section className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <span className="mono text-[11px] uppercase tracking-[0.16em] text-[var(--text-dim)]">
              Results
            </span>
            <div className="flex items-center gap-3 text-[10px] normal-case text-[var(--text-dim)]">
              {runningCount > 0 && <span>{runningCount} running — safe to leave open</span>}
              <button
                onClick={clearFinished}
                className="inline-flex items-center rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3 py-1.5 text-sm font-medium text-[var(--text-dim)] transition-colors hover:border-[var(--border-strong)] hover:text-white"
              >
                Clear finished
              </button>
            </div>
          </div>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {jobs.map((job) => (
              <button
                key={job.id}
                onClick={() => setActiveJob(job.id)}
                className={`min-h-[132px] rounded-lg border p-4 text-left transition-colors ${
                  activeJob?.id === job.id
                    ? "border-brand-500 bg-brand-500/10"
                    : "border-[var(--border)] bg-[var(--bg-elev-2)] hover:border-[var(--border-strong)]"
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <span className="text-lg font-medium leading-tight text-white">{job.label}</span>
                  <StatusBadge job={job} />
                </div>
                <div className="mt-4 text-sm text-[var(--text-dim)]">
                  {formatTime(job.startedAt)}
                  {job.status === "done" && ` · ${(job.matchCount ?? job.rows.length).toLocaleString()} results`}
                  {job.status === "running" && job.rows.length > 0 && ` · ${job.rows.length} matches so far`}
                </div>
              </button>
            ))}
          </div>

          {activeJob && activeJob.status === "running" && activeJob.rows.length === 0 && (
            <div className="p-6 text-sm text-[var(--text-dim)]">
              Scanning the universe — rows appear here as soon as a stock passes your filters.
            </div>
          )}
          {activeJob && activeJob.status === "error" && (
            <div className="bg-red-900/10 p-4 text-sm text-red-300">
              {activeJob.error || "Screener failed"}
            </div>
          )}
          {activeJob && (activeJob.rows.length > 0 || activeJob.status === "done") && (
            <>
              <div className="flex items-center justify-between rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] px-4 py-2.5">
                <div className="min-w-0">
                  <span className="text-sm font-medium text-white">{activeJob.label}</span>
                  <span className="ml-2 text-[11px] text-[var(--text-dim)]">{jobSummary(activeJob)}</span>
                </div>
                <button
                  onClick={() => removeJob(activeJob.id)}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3 py-1.5 text-sm font-medium text-[var(--text-dim)] transition-colors hover:border-[var(--border-strong)] hover:text-white"
                  aria-label="Remove screen run"
                >
                  <Trash2 className="h-4 w-4" />
                  Remove
                </button>
              </div>
              <ScreenResultDetail
                title={activeJob.label}
                subtitle={jobSummary(activeJob)}
                filters={paramsToFilters(activeJob.params, activeJobStrategy)}
                rows={activeJob.rows}
                screenColumns={screenColumnsForRun(activeJob.params, activeJobStrategy)}
                navigation={{
                  contextId: `screener-job-${activeJob.id}`,
                  backHref: "/screener",
                  backLabel: "Screener results",
                }}
              />
              {activeJob.status === "running" && (
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] px-4 py-2 text-[11px] text-[var(--text-dim)]">
                  <span>
                    {(() => {
                      const total = activeJob.scanTotal ?? activeJob.scannedSize;
                      if (total == null) {
                        return activeJob.statusMessage ?? "Starting scan…";
                      }
                      const done = activeJob.processed ?? 0;
                      return `Scanned ${done.toLocaleString()} / ${total.toLocaleString()}`;
                    })()}
                  </span>
                  {activeJob.statusMessage && (
                    <span className="text-[var(--text-fade)]">{activeJob.statusMessage}</span>
                  )}
                  {activeJob.rows.length > 0 && (
                    <span className="text-[var(--text-fade)]">
                      {activeJob.rows.length.toLocaleString()} passed
                    </span>
                  )}
                </div>
              )}
            </>
          )}
        </section>
      ) : null}
    </div>
  );
}

function DropdownOverlay({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
}) {
  if (!open || typeof document === "undefined") return null;
  return createPortal(
    <div className="fixed inset-0 z-[100] flex items-start justify-center overflow-y-auto p-4 sm:p-6 md:items-center">
      <div className="fixed inset-0 bg-black/60 backdrop-blur-md" onClick={onClose} aria-hidden />
      <div className="dropdown-panel animate-rise relative z-10 my-auto flex h-[88vh] max-h-[88vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl shadow-2xl">
        <div className="flex items-center justify-between gap-3 border-b border-[var(--border)] px-4 py-3">
          <span className="text-sm font-medium text-white">{title}</span>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-md p-1 text-[var(--text-fade)] transition-colors hover:bg-white/[0.05] hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-3">{children}</div>
      </div>
    </div>,
    document.body,
  );
}

/** Money filter input that accepts K/M/B/T shorthand (e.g. 500M, 2B). */
function MoneyInput({
  id,
  value,
  onChange,
  placeholder,
  className,
}: {
  id?: string;
  value: number | "" | undefined;
  onChange: (v: number | "") => void;
  placeholder?: string;
  className?: string;
}) {
  const [text, setText] = useState(() =>
    value === "" || value == null ? "" : abbrevNumber(Number(value)),
  );
  const [focused, setFocused] = useState(false);
  // Sync from external changes (preset load, clear) only when not being edited,
  // so reformatting never fights what the user is typing.
  useEffect(() => {
    if (!focused) setText(value === "" || value == null ? "" : abbrevNumber(Number(value)));
  }, [value, focused]);
  return (
    <input
      id={id}
      type="text"
      inputMode="decimal"
      value={text}
      placeholder={placeholder}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      onChange={(e) => {
        const raw = e.target.value;
        setText(raw);
        onChange(raw.trim() === "" ? "" : parseAbbrevNumber(raw) ?? "");
      }}
      className={className}
    />
  );
}

function SectionLabel({ step, children }: { step?: number; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2 mono text-[11px] uppercase tracking-[0.16em] text-[var(--text-fade)]">
      {step != null && (
        <span className="flex h-4 w-4 items-center justify-center rounded-full border border-[var(--border-strong)] text-[9px] text-[var(--text-dim)]">
          {step}
        </span>
      )}
      <span className="flex items-center text-[var(--text-dim)]">{children}</span>
    </div>
  );
}

function strategyFilterLabels(strategy?: StrategyOption): string[] {
  if (!strategy) return [];
  return strategy.filters.map((filter) => {
    if (filter.label) return filter.label;
    const metric = METRICS.find((item) => item.field === filter.field);
    return `${metric?.label ?? prettyParam(filter.field)} ${filter.cmp} ${formatFilterValue(
      filter.field,
      filter.threshold,
    )}`;
  });
}

function paramsToFilters(
  params?: Record<string, string | number | boolean | undefined>,
  strategy?: StrategyOption,
) {
  const labels = strategyFilterLabels(strategy);
  if (!params) return labels;

  for (const [key, value] of Object.entries(params)) {
    const match = /^(min|max)_(.+)$/.exec(key);
    if (!match || value == null || value === "") continue;
    const [, bound, field] = match;
    const metric = METRICS.find((item) => item.field === field);
    const years =
      metric?.cagr || metric?.yearWindow
        ? Number(params[`${field}_years`] ?? metricDefaultYears(metric))
        : null;
    const metricLabel = `${metric?.label ?? prettyParam(field)}${years ? ` ${years}y` : ""}`;
    const comparator = bound === "min" ? "≥" : "≤";
    labels.push(`${metricLabel} ${comparator} ${formatFilterValue(field, Number(value))}`);
  }

  return Array.from(new Set(labels));
}

function formatFilterValue(field: string, value: number): string {
  const metric = METRICS.find((item) => item.field === field);
  const compact = (number: number) =>
    number.toLocaleString("en-US", { maximumFractionDigits: 2 });
  if (metric?.kind === "percent") return `${compact(value * 100)}%`;
  if (metric?.kind === "money") return `$${abbrevNumber(value)}`;
  if (metric?.kind === "multiple") return `${compact(value)}×`;
  return compact(value);
}

function prettyParam(key: string) {
  return key
    .replace(/^min_/, "Min ")
    .replace(/^max_/, "Max ")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function StatusBadge({ job }: { job: ScreenerJob }) {
  const cls =
    job.status === "running"
      ? "border-brand-500/50 text-brand-200"
      : job.status === "error"
      ? "border-red-800 text-red-300"
      : "border-emerald-800 text-emerald-300";
  return (
    <span className={`rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-wider ${cls}`}>
      {job.status}
    </span>
  );
}

function formatTime(ts: number) {
  return new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
    second: "2-digit",
  }).format(ts);
}

function jobSummary(job: ScreenerJob) {
  if (job.status === "running") {
    const total = job.scanTotal ?? job.scannedSize;
    const prog =
      total != null
        ? ` · scanned ${(job.processed ?? 0).toLocaleString()}/${total.toLocaleString()}`
        : "";
    const hits =
      job.rows.length > 0 ? ` · ${job.rows.length.toLocaleString()} matches` : "";
    return `Running${prog}${hits}`;
  }
  if (job.status === "error") return "Failed";
  const scanned = job.scannedSize ?? job.universeSize;
  const universe = job.universeSize;
  const scope = scanned && universe ? ` · scanned ${scanned.toLocaleString()} of ${universe.toLocaleString()}` : "";
  return `${(job.matchCount ?? job.rows.length).toLocaleString()} results${scope}`;
}
