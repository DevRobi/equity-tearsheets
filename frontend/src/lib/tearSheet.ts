"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

type State = {
  lastTicker: string | null;
  setTicker: (ticker: string) => void;
};

export const useTearSheet = create<State>()(
  persist(
    (set) => ({
      lastTicker: null,
      setTicker: (ticker) => {
        const normalized = ticker.toUpperCase().trim();
        if (!normalized) return;
        set({ lastTicker: normalized });
      },
    }),
    { name: "valueline:tear-sheet" },
  ),
);
