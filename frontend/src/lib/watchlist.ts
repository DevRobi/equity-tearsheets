"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import { account, getWatchlist, setWatchlist as apiSet, type WatchlistItemDto } from "./api";
import { useAuth } from "./auth";

type State = {
  tickers: string[];
  theses: Record<string, string>;
  meta: Record<string, { rating: number; tag: string }>;
  entry: Record<string, { addedAt: number; addedPrice: number | null }>;
  add: (t: string, addedPrice?: number | null) => void;
  remove: (t: string) => void;
  set: (ts: string[]) => void;
  setThesis: (ticker: string, thesis: string) => void;
  setRating: (ticker: string, rating: number) => void;
  setTag: (ticker: string, tag: string) => void;
  setAddedPrice: (ticker: string, addedPrice: number) => void;
  hydrateFromServer: () => Promise<void>;
};

function toAccountItem(
  ticker: string,
  state: Pick<State, "meta" | "theses">,
): Partial<WatchlistItemDto> & { ticker: string } {
  return {
    ticker,
    thesis: state.theses[ticker] ?? null,
    rating: state.meta[ticker]?.rating ?? 0,
    tag: state.meta[ticker]?.tag || null,
  };
}

function syncTickersToServer(tickers: string[]) {
  const token = useAuth.getState().token;
  if (token) {
    void account.replaceWatchlist(token, tickers).catch(() => {});
    return;
  }
  void apiSet(tickers).catch(() => {});
}

function syncItemToServer(ticker: string, state: Pick<State, "meta" | "theses">) {
  const token = useAuth.getState().token;
  if (!token) return;
  void account.upsertWatchlist(token, toAccountItem(ticker, state)).catch(() => {});
}

async function pushAllToAccount(state: Pick<State, "meta" | "theses" | "tickers">) {
  const token = useAuth.getState().token;
  if (!token) return;
  await account.replaceWatchlist(token, state.tickers);
  await Promise.all(
    state.tickers.map((ticker) =>
      account.upsertWatchlist(token, toAccountItem(ticker, state)).catch(() => null),
    ),
  );
}

export const useWatchlist = create<State>()(
  persist(
    (set, get) => ({
      tickers: [],
      theses: {},
      meta: {},
      entry: {},
      add: (t, addedPrice) => {
        const u = t.toUpperCase().trim();
        if (!u) return;
        const next = Array.from(new Set([...get().tickers, u]));
        const entry = { ...get().entry };
        if (!entry[u]) {
          entry[u] = { addedAt: Date.now(), addedPrice: addedPrice ?? null };
        }
        set({ tickers: next, entry });
        syncTickersToServer(next);
      },
      remove: (t) => {
        const u = t.toUpperCase().trim();
        const next = get().tickers.filter((x) => x !== u);
        const { [u]: _removed, ...theses } = get().theses;
        const { [u]: _removedMeta, ...meta } = get().meta;
        const { [u]: _removedEntry, ...entry } = get().entry;
        set({ tickers: next, theses, meta, entry });
        syncTickersToServer(next);
      },
      set: (ts) => {
        const next = Array.from(new Set(ts.map((t) => t.toUpperCase())));
        const entry = { ...get().entry };
        for (const u of next) {
          if (!entry[u]) entry[u] = { addedAt: Date.now(), addedPrice: null };
        }
        set({ tickers: next, entry });
        syncTickersToServer(next);
      },
      setThesis: (ticker, thesis) => {
        const normalized = ticker.toUpperCase().trim();
        if (!normalized) return;
        set((state) => ({
          theses: {
            ...state.theses,
            [normalized]: thesis,
          },
        }));
        syncItemToServer(normalized, get());
      },
      setRating: (ticker, rating) => {
        const normalized = ticker.toUpperCase().trim();
        if (!normalized) return;
        const clamped = Math.max(0, Math.min(5, Math.round(rating)));
        set((state) => ({
          meta: {
            ...state.meta,
            [normalized]: {
              rating: clamped,
              tag: state.meta[normalized]?.tag ?? "",
            },
          },
        }));
        syncItemToServer(normalized, get());
      },
      setTag: (ticker, tag) => {
        const normalized = ticker.toUpperCase().trim();
        if (!normalized) return;
        set((state) => ({
          meta: {
            ...state.meta,
            [normalized]: {
              rating: state.meta[normalized]?.rating ?? 0,
              tag,
            },
          },
        }));
        syncItemToServer(normalized, get());
      },
      setAddedPrice: (ticker, addedPrice) => {
        const normalized = ticker.toUpperCase().trim();
        if (!normalized || !(addedPrice > 0)) return;
        set((state) => ({
          entry: {
            ...state.entry,
            [normalized]: {
              addedAt: state.entry[normalized]?.addedAt ?? Date.now(),
              addedPrice,
            },
          },
        }));
      },
      hydrateFromServer: async () => {
        const token = useAuth.getState().token;
        try {
          if (token) {
            const { items } = await account.getWatchlist(token);
            if (items.length) {
              const tickers = items.map((item) => item.ticker);
              const theses: Record<string, string> = {};
              const meta: Record<string, { rating: number; tag: string }> = {};
              const entry = { ...get().entry };
              for (const item of items) {
                if (item.thesis) theses[item.ticker] = item.thesis;
                meta[item.ticker] = {
                  rating: item.rating ?? 0,
                  tag: item.tag ?? "",
                };
                if (!entry[item.ticker]) {
                  entry[item.ticker] = { addedAt: Date.now(), addedPrice: null };
                }
              }
              set({ tickers, theses, meta, entry });
            } else if (get().tickers.length) {
              await pushAllToAccount(get());
            }
            return;
          }

          const r = await getWatchlist();
          if (r.tickers.length) {
            const entry = { ...get().entry };
            for (const ticker of r.tickers) {
              if (!entry[ticker]) entry[ticker] = { addedAt: Date.now(), addedPrice: null };
            }
            set({ tickers: r.tickers, entry });
          }
        } catch {}
      },
    }),
    { name: "valueline:watchlist" },
  ),
);
