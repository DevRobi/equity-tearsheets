"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

export type ScreenerColumnId =
  | "ncav_to_market_cap"
  | "roe"
  | "revenue_3y"
  | "pe_ttm"
  | "p_book"
  | "p_fcf"
  | "roic"
  | "fcf_margin"
  | "fcf_5y"
  | "fcf_positive_yoy_years"
  | "price_return_5y"
  | "fcf_to_ni"
  | "peg"
  | "ev_ebit"
  | "ev_ebitda"
  | "spinoff_curated"
  | "hf_ideas_q4_2025";

/** Shown by default immediately after Mkt Cap. */
export const DEFAULT_METRIC_COLUMN_IDS: ScreenerColumnId[] = [
  "ncav_to_market_cap",
  "roe",
  "revenue_3y",
  "pe_ttm",
  "p_book",
  "p_fcf",
];

/** Extra columns the user can turn on. */
export const OPTIONAL_COLUMN_IDS: ScreenerColumnId[] = [
  "roic",
  "fcf_margin",
  "fcf_5y",
  "fcf_positive_yoy_years",
  "price_return_5y",
  "fcf_to_ni",
  "peg",
  "ev_ebit",
  "ev_ebitda",
  "spinoff_curated",
  "hf_ideas_q4_2025",
];

export const SCREENER_COLUMN_LABELS: Record<ScreenerColumnId, string> = {
  ncav_to_market_cap: "NCAV/Mkt",
  roe: "ROE",
  revenue_3y: "Rev 3y",
  pe_ttm: "P/E",
  p_book: "P/B",
  p_fcf: "P/FCF",
  roic: "ROIC",
  fcf_margin: "FCF Margin",
  fcf_5y: "FCF 5y",
  fcf_positive_yoy_years: "FCF YoY",
  price_return_5y: "5y Ret",
  fcf_to_ni: "FCF / Net Income",
  peg: "PEG",
  ev_ebit: "EV/EBIT",
  ev_ebitda: "EV/EBITDA",
  spinoff_curated: "Spinoff list",
  hf_ideas_q4_2025: "HF Q4'25",
};

type State = {
  optionalVisible: ScreenerColumnId[];
  toggleOptional: (id: ScreenerColumnId) => void;
  setOptionalVisible: (ids: ScreenerColumnId[]) => void;
};

export const useScreenerColumns = create<State>()(
  persist(
    (set, get) => ({
      optionalVisible: [],
      toggleOptional: (id) => {
        const cur = get().optionalVisible;
        if (cur.includes(id)) {
          set({ optionalVisible: cur.filter((x) => x !== id) });
        } else {
          set({ optionalVisible: [...cur, id] });
        }
      },
      setOptionalVisible: (ids) => {
        const allowed = new Set(OPTIONAL_COLUMN_IDS);
        set({
          optionalVisible: ids.filter((id) => allowed.has(id)),
        });
      },
    }),
    { name: "valueline:screener-columns" },
  ),
);

export function visibleMetricColumnIds(optionalVisible: ScreenerColumnId[]): ScreenerColumnId[] {
  const extra = OPTIONAL_COLUMN_IDS.filter((id) => optionalVisible.includes(id));
  return [...DEFAULT_METRIC_COLUMN_IDS, ...extra];
}
