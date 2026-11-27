"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import { parseAbbrevNumber } from "./format";
import {
  SCREENER_METRICS,
  SCREENER_METRIC_GROUPS,
  type ScreenerMetricKind,
} from "@/lib/screenerMetrics";

export type ResultFilterCmp = ">=" | "<=" | "<" | ">";

export type ResultFilterKind = ScreenerMetricKind;

export type ResultFilterField = {
  field: string;
  label: string;
  kind: ResultFilterKind;
  group: string;
  cagr?: boolean;
  yearWindow?: {
    maxYears: number;
    defaultYears: number;
  };
};

export const RESULT_FILTER_FIELDS: ResultFilterField[] = [
  ...SCREENER_METRICS.map(({ field, label, kind, group, cagr, yearWindow }) => ({
    field,
    label,
    kind,
    group,
    cagr,
    yearWindow,
  })),
  { field: "spinoff_curated", label: "On spinoff list", kind: "count", group: "Lists" },
  { field: "hf_ideas_q4_2025", label: "On HF Q4'25 list", kind: "count", group: "Lists" },
];

export const RESULT_FILTER_FIELD_BY_KEY = new Map(
  RESULT_FILTER_FIELDS.map((f) => [f.field, f]),
);

export const RESULT_FILTER_GROUPS = Array.from(
  new Set([...SCREENER_METRIC_GROUPS, "Lists"]),
);

export const RESULT_FILTER_CMP_OPTIONS: { value: ResultFilterCmp; label: string }[] = [
  { value: "<=", label: "≤" },
  { value: "<", label: "<" },
  { value: ">=", label: "≥" },
  { value: ">", label: ">" },
];

export type ResultFilterRule = {
  id: string;
  field: string;
  cmp: ResultFilterCmp;
  value: string;
  /** Selected window in years for CAGR and other windowed metrics. */
  years?: number;
};

/** Row field a rule reads: windowed metrics resolve to ``<field>_<years>``. */
export function ruleRowKey(rule: ResultFilterRule): string {
  const def = RESULT_FILTER_FIELD_BY_KEY.get(rule.field);
  if (def?.cagr || def?.yearWindow) {
    return `${rule.field}_${rule.years ?? def.yearWindow?.defaultYears ?? 3}`;
  }
  return rule.field;
}

function makeRuleId(): string {
  return `rf_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
}

export function createEmptyRule(): ResultFilterRule {
  return { id: makeRuleId(), field: "pe_ttm", cmp: "<=", value: "" };
}

export function valuePlaceholder(fieldKey: string): string {
  const def = RESULT_FILTER_FIELD_BY_KEY.get(fieldKey);
  if (!def) return "Value";
  switch (def.kind) {
    case "percent":
      return "e.g. 15 (%)";
    case "money":
      return "e.g. 5B or 500M";
    case "count":
      return def.field.includes("spinoff") || def.field.includes("hf_") ? "1 = yes" : "e.g. 3";
    default:
      return "e.g. 10";
  }
}

function parseThreshold(def: ResultFilterField, raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  // Money fields accept K/M/B/T shorthand (500M, 2B, 1T).
  if (def.kind === "money") return parseAbbrevNumber(trimmed);
  const n = Number(trimmed);
  if (!Number.isFinite(n)) return null;
  if (def.kind === "percent") return n / 100;
  return n;
}

function rowNumber(row: Record<string, unknown>, field: string): number | null {
  const v = row[field];
  if (v == null || v === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

function compare(rv: number, th: number, cmp: ResultFilterCmp): boolean {
  switch (cmp) {
    case ">=":
      return rv >= th;
    case "<=":
      return rv <= th;
    case "<":
      return rv < th;
    case ">":
      return rv > th;
    default:
      return true;
  }
}

/** Client-side filters applied after the screener returns rows. */
export function applyResultFilters(
  rows: Record<string, unknown>[],
  rules: ResultFilterRule[],
): Record<string, unknown>[] {
  const active = rules.filter((r) => r.value.trim() !== "");
  if (active.length === 0) return rows;

  return rows.filter((row) => {
    for (const rule of active) {
      const def = RESULT_FILTER_FIELD_BY_KEY.get(rule.field);
      if (!def) continue;
      const threshold = parseThreshold(def, rule.value);
      if (threshold == null) continue;
      const rv = rowNumber(row, ruleRowKey(rule));
      if (rv == null) return false;
      if (!compare(rv, threshold, rule.cmp)) return false;
    }
    return true;
  });
}

export function describeRule(rule: ResultFilterRule): string {
  const def = RESULT_FILTER_FIELD_BY_KEY.get(rule.field);
  const label = def?.label ?? rule.field;
  const yrs =
    def?.cagr || def?.yearWindow
      ? ` ${rule.years ?? def.yearWindow?.defaultYears ?? 3}y`
      : "";
  const cmp =
    RESULT_FILTER_CMP_OPTIONS.find((o) => o.value === rule.cmp)?.label ?? rule.cmp;
  const suffix = def?.kind === "percent" ? "%" : "";
  return `${label}${yrs} ${cmp} ${rule.value}${suffix}`;
}

type State = {
  rules: ResultFilterRule[];
  rulesByScope: Record<string, ResultFilterRule[]>;
  addRule: (scope?: string) => void;
  removeRule: (id: string, scope?: string) => void;
  updateRule: (
    id: string,
    patch: Partial<Omit<ResultFilterRule, "id">>,
    scope?: string,
  ) => void;
  clearRules: (scope?: string) => void;
};

export type ResultFilterStore = State;

/** Factory so independent surfaces (screener, superinvestors) get separate rule sets. */
function makeResultFilterStore(persistName: string) {
  return create<State>()(
    persist(
      (set) => ({
        rules: [],
        rulesByScope: {},
        addRule: (scope) =>
          set((s) =>
            scope
              ? {
                  rulesByScope: {
                    ...s.rulesByScope,
                    [scope]: [...(s.rulesByScope[scope] ?? []), createEmptyRule()],
                  },
                }
              : { rules: [...s.rules, createEmptyRule()] },
          ),
        removeRule: (id, scope) =>
          set((s) =>
            scope
              ? {
                  rulesByScope: {
                    ...s.rulesByScope,
                    [scope]: (s.rulesByScope[scope] ?? []).filter((r) => r.id !== id),
                  },
                }
              : { rules: s.rules.filter((r) => r.id !== id) },
          ),
        updateRule: (id, patch, scope) =>
          set((s) =>
            scope
              ? {
                  rulesByScope: {
                    ...s.rulesByScope,
                    [scope]: (s.rulesByScope[scope] ?? []).map((r) =>
                      r.id === id ? { ...r, ...patch } : r,
                    ),
                  },
                }
              : {
                  rules: s.rules.map((r) => (r.id === id ? { ...r, ...patch } : r)),
                },
          ),
        clearRules: (scope) =>
          set((s) =>
            scope
              ? {
                  rulesByScope: {
                    ...s.rulesByScope,
                    [scope]: [],
                  },
                }
              : { rules: [] },
          ),
      }),
      { name: persistName },
    ),
  );
}

export const useScreenerResultFilters = makeResultFilterStore("valueline:screener-result-filters");
export const useSuperinvestorResultFilters = makeResultFilterStore(
  "valueline:superinvestor-result-filters",
);
