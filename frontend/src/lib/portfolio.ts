"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import { account, type PositionDto } from "./api";
import { useAuth } from "./auth";

export type PortfolioPosition = {
  ticker: string;
  addedAt: number;
  thesis?: string;
  /** Price captured when the position was added, for "return since added". */
  addedPrice?: number | null;
  /** Conviction, 0-5 stars. */
  rating?: number;
  tag?: string;
};

type State = {
  positions: PortfolioPosition[];
  add: (ticker: string, addedPrice?: number | null) => void;
  remove: (ticker: string) => void;
  setThesis: (ticker: string, thesis: string) => void;
  setAddedPrice: (ticker: string, addedPrice: number) => void;
  setRating: (ticker: string, rating: number) => void;
  setTag: (ticker: string, tag: string) => void;
  hydrateFromServer: () => Promise<void>;
};

function toDto(position: PortfolioPosition): PositionDto {
  return {
    ticker: position.ticker,
    shares: 0,
    cost_basis: null,
    notes: null,
    thesis: position.thesis ?? null,
    rating: position.rating ?? 0,
    tag: position.tag ?? null,
    added_at: position.addedAt,
    added_price: position.addedPrice ?? null,
  };
}

function fromDto(dto: PositionDto): PortfolioPosition {
  return {
    ticker: dto.ticker,
    addedAt: dto.added_at ?? Date.now(),
    thesis: dto.thesis ?? undefined,
    rating: dto.rating,
    tag: dto.tag ?? undefined,
    addedPrice: dto.added_price,
  };
}

function pushToServer(positions: PortfolioPosition[]) {
  const token = useAuth.getState().token;
  if (!token) return;
  void account
    .replacePortfolio(token, positions.map(toDto))
    .catch(() => {});
}

export const usePortfolio = create<State>()(
  persist(
    (set, get) => ({
      positions: [],
      add: (ticker, addedPrice) => {
        const normalized = ticker.toUpperCase().trim();
        if (!normalized) return;
        if (get().positions.some((position) => position.ticker === normalized)) return;
        const next = [
          { ticker: normalized, addedAt: Date.now(), addedPrice: addedPrice ?? null },
          ...get().positions,
        ];
        set({ positions: next });
        pushToServer(next);
      },
      remove: (ticker) => {
        const normalized = ticker.toUpperCase().trim();
        const next = get().positions.filter((position) => position.ticker !== normalized);
        set({ positions: next });
        pushToServer(next);
      },
      setThesis: (ticker, thesis) => {
        const normalized = ticker.toUpperCase().trim();
        if (!normalized) return;
        const next = get().positions.map((position) =>
          position.ticker === normalized ? { ...position, thesis } : position,
        );
        set({ positions: next });
        pushToServer(next);
      },
      setAddedPrice: (ticker, addedPrice) => {
        const normalized = ticker.toUpperCase().trim();
        if (!normalized || !(addedPrice > 0)) return;
        const next = get().positions.map((position) =>
          position.ticker === normalized ? { ...position, addedPrice } : position,
        );
        set({ positions: next });
        pushToServer(next);
      },
      setRating: (ticker, rating) => {
        const normalized = ticker.toUpperCase().trim();
        if (!normalized) return;
        const clamped = Math.max(0, Math.min(5, Math.round(rating)));
        const next = get().positions.map((position) =>
          position.ticker === normalized ? { ...position, rating: clamped } : position,
        );
        set({ positions: next });
        pushToServer(next);
      },
      setTag: (ticker, tag) => {
        const normalized = ticker.toUpperCase().trim();
        if (!normalized) return;
        const next = get().positions.map((position) =>
          position.ticker === normalized ? { ...position, tag } : position,
        );
        set({ positions: next });
        pushToServer(next);
      },
      hydrateFromServer: async () => {
        const token = useAuth.getState().token;
        if (!token) return;
        try {
          const { positions } = await account.getPortfolio(token);
          if (positions.length) {
            set({ positions: positions.map(fromDto) });
          } else if (get().positions.length) {
            pushToServer(get().positions);
          }
        } catch {
          /* ignore */
        }
      },
    }),
    { name: "valueline:portfolio" },
  ),
);
