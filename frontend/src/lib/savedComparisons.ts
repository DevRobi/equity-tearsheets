"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

export type SavedComparison = {
  id: string;
  label: string;
  tickers: string[];
  metrics: string[];
  savedAt: number;
};

type SaveComparisonInput = {
  label: string;
  tickers: string[];
  metrics: string[];
};

type State = {
  comparisons: SavedComparison[];
  saveComparison: (input: SaveComparisonInput) => SavedComparison;
  removeComparison: (id: string) => void;
};

function makeId() {
  return `cmp-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function normalizeTickers(tickers: string[]) {
  return Array.from(new Set(tickers.map((ticker) => ticker.trim().toUpperCase()).filter(Boolean)));
}

function normalizeMetrics(metrics: string[]) {
  return Array.from(new Set(metrics.map((metric) => metric.trim()).filter(Boolean)));
}

export const useSavedComparisons = create<State>()(
  persist(
    (set, get) => ({
      comparisons: [],
      saveComparison: (input) => {
        const label = input.label.trim().slice(0, 120) || "Saved comparison";
        const existing = get().comparisons.find(
          (comparison) => comparison.label.toLowerCase() === label.toLowerCase(),
        );
        const saved: SavedComparison = {
          id: existing?.id ?? makeId(),
          label,
          tickers: normalizeTickers(input.tickers),
          metrics: normalizeMetrics(input.metrics),
          savedAt: Date.now(),
        };
        set((state) => ({
          comparisons: [
            saved,
            ...state.comparisons.filter((comparison) => comparison.id !== saved.id),
          ].slice(0, 50),
        }));
        return saved;
      },
      removeComparison: (id) => {
        set((state) => ({
          comparisons: state.comparisons.filter((comparison) => comparison.id !== id),
        }));
      },
    }),
    { name: "valueline:saved-comparisons" },
  ),
);
