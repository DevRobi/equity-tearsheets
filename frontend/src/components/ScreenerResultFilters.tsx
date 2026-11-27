"use client";

import { useMemo, useState } from "react";
import { Check, ChevronDown, Plus, Search, Trash2, X } from "lucide-react";
import {
  RESULT_FILTER_CMP_OPTIONS,
  RESULT_FILTER_FIELD_BY_KEY,
  RESULT_FILTER_FIELDS,
  valuePlaceholder,
  useScreenerResultFilters,
  type ResultFilterStore,
} from "@/lib/screenerResultFilters";

export function ScreenerResultFilters({
  totalRows,
  filteredRows,
  useStore = useScreenerResultFilters,
  scope,
}: {
  totalRows: number;
  filteredRows: number;
  /** Which rule store to bind (defaults to the screener's). */
  useStore?: () => ResultFilterStore;
  /** Keeps refine rules isolated to one result set. */
  scope?: string;
}) {
  const store = useStore();
  const rules = scope ? store.rulesByScope[scope] ?? [] : store.rules;
  const { addRule, removeRule, updateRule, clearRules } = store;
  const activeCount = rules.filter((r) => r.value.trim() !== "").length;

  return (
    <div className="border-b border-[var(--border)] px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-[10px] uppercase tracking-widest text-[var(--text-fade)]">
            Refine results
          </span>
          {activeCount > 0 && (
            <span className="text-[11px] text-[var(--text-dim)]">
              {filteredRows.toLocaleString()} of {totalRows.toLocaleString()} rows
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {rules.length > 0 && (
            <button
              type="button"
              onClick={() => clearRules(scope)}
              className="text-[11px] text-[var(--text-dim)] hover:text-white"
            >
              Clear all
            </button>
          )}
          <button
            type="button"
            onClick={() => addRule(scope)}
            className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] px-2 py-1 text-[11px] text-[var(--text-dim)] hover:border-[var(--border-strong)] hover:text-white"
          >
            <Plus className="h-3 w-3" />
            Add filter
          </button>
        </div>
      </div>

      {rules.length === 0 ? (
        <p className="mt-2 text-[11px] text-[var(--text-fade)]">
          After a run finishes, add rules like P/E ≤ 10 or ROE ≥ 15% to narrow the table (does not
          re-scan).
        </p>
      ) : (
        <div className="mt-3 space-y-2">
          {rules.map((rule) => (
            <div
              key={rule.id}
              className="flex flex-wrap items-center gap-2 rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)]/60 px-2 py-1.5"
            >
              <ResultFilterFieldCombobox
                value={rule.field}
                onChange={(field) => updateRule(rule.id, { field }, scope)}
              />
              {(RESULT_FILTER_FIELD_BY_KEY.get(rule.field)?.cagr ||
                RESULT_FILTER_FIELD_BY_KEY.get(rule.field)?.yearWindow) && (
                <select
                  value={
                    rule.years ??
                    RESULT_FILTER_FIELD_BY_KEY.get(rule.field)?.yearWindow?.defaultYears ??
                    3
                  }
                  onChange={(e) =>
                    updateRule(rule.id, { years: Number(e.target.value) }, scope)
                  }
                  className="select-panel w-16 rounded border px-2 py-1 text-center text-xs outline-none focus:border-[var(--border-strong)]"
                  aria-label="Metric window in years"
                >
                  {Array.from(
                    {
                      length:
                        RESULT_FILTER_FIELD_BY_KEY.get(rule.field)?.yearWindow?.maxYears ?? 10,
                    },
                    (_, i) => i + 1,
                  ).map((y) => (
                    <option key={y} value={y}>
                      {y}y
                    </option>
                  ))}
                </select>
              )}
              <select
                value={rule.cmp}
                onChange={(e) =>
                  updateRule(
                    rule.id,
                    { cmp: e.target.value as typeof rule.cmp },
                    scope,
                  )
                }
                className="select-panel w-14 rounded border px-2 py-1 text-center text-xs outline-none focus:border-[var(--border-strong)]"
                aria-label="Comparator"
              >
                {RESULT_FILTER_CMP_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
              <input
                type="text"
                inputMode="decimal"
                value={rule.value}
                onChange={(e) => updateRule(rule.id, { value: e.target.value }, scope)}
                placeholder={valuePlaceholder(rule.field)}
                className="w-28 rounded border border-[var(--border)] bg-[var(--bg-elev)] px-2 py-1 text-xs text-white outline-none focus:border-brand-500"
              />
              <button
                type="button"
                onClick={() => removeRule(rule.id, scope)}
                className="rounded p-1 text-[var(--text-fade)] hover:bg-[var(--bg-elev)] hover:text-red-400"
                aria-label="Remove filter"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}

      {activeCount > 0 && filteredRows === 0 && totalRows > 0 && (
        <p className="mt-2 flex items-center gap-1 text-[11px] text-amber-300/90">
          <X className="h-3 w-3 shrink-0" />
          No rows match your refine filters. Loosen or remove a rule.
        </p>
      )}
    </div>
  );
}

function ResultFilterFieldCombobox({
  value,
  onChange,
}: {
  value: string;
  onChange: (field: string) => void;
}) {
  const selected = RESULT_FILTER_FIELD_BY_KEY.get(value);
  const [query, setQuery] = useState(selected?.label ?? value);
  const [open, setOpen] = useState(false);
  const matches = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized || normalized === selected?.label.toLowerCase()) {
      return RESULT_FILTER_FIELDS.slice(0, 18);
    }
    const tokens = normalized.split(/\s+/).filter(Boolean);
    return RESULT_FILTER_FIELDS.filter((field) => {
      const haystack = `${field.label} ${field.field.replace(/_/g, " ")} ${field.group}`.toLowerCase();
      return tokens.every((token) => haystack.includes(token));
    }).slice(0, 18);
  }, [query, selected?.label]);

  const choose = (field: string) => {
    onChange(field);
    setQuery(RESULT_FILTER_FIELD_BY_KEY.get(field)?.label ?? field);
    setOpen(false);
  };

  return (
    <div className="relative min-w-[210px] flex-1 sm:max-w-[260px]">
      <label className="flex items-center gap-1.5 rounded border border-[var(--border)] bg-[var(--bg-elev)] px-2 py-1 focus-within:border-brand-500">
        <Search className="h-3.5 w-3.5 shrink-0 text-[var(--text-fade)]" />
        <input
          type="text"
          value={query}
          onFocus={() => {
            setQuery("");
            setOpen(true);
          }}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onBlur={() => {
            window.setTimeout(() => {
              setOpen(false);
              setQuery(RESULT_FILTER_FIELD_BY_KEY.get(value)?.label ?? value);
            }, 120);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && matches[0]) {
              e.preventDefault();
              choose(matches[0].field);
            } else if (e.key === "Escape") {
              setOpen(false);
              setQuery(RESULT_FILTER_FIELD_BY_KEY.get(value)?.label ?? value);
            }
          }}
          aria-label="Search filter field"
          aria-autocomplete="list"
          aria-expanded={open}
          placeholder="Search filters"
          className="min-w-0 flex-1 bg-transparent text-xs text-white outline-none"
        />
        <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[var(--text-fade)]" />
      </label>
      {open && (
        <div className="absolute left-0 top-full z-50 mt-1 max-h-64 w-full min-w-[260px] overflow-y-auto rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elev)] p-1 shadow-2xl">
          {matches.length > 0 ? (
            matches.map((field) => (
              <button
                key={field.field}
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(field.field)}
                className="flex w-full items-center justify-between gap-3 rounded px-2 py-1.5 text-left hover:bg-white/[0.06]"
              >
                <span className="min-w-0">
                  <span className="block truncate text-xs text-white">{field.label}</span>
                  <span className="block truncate text-[10px] text-[var(--text-fade)]">
                    {field.group}
                  </span>
                </span>
                {field.field === value && <Check className="h-3.5 w-3.5 shrink-0 text-brand-300" />}
              </button>
            ))
          ) : (
            <p className="px-2 py-4 text-center text-xs text-[var(--text-dim)]">
              No matching filters.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
