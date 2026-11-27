"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

export type FollowedPortfolio = {
  id: string;
  label: string;
  tickers: string[];
  /** Platform user id when following an investor account. */
  userId?: number;
  /** Original share link or raw input it was created from. */
  source?: string;
  addedAt: number;
};

export type ParsedShareInput = {
  tickers: string[];
  userId: number | null;
};

type FollowInput = {
  label?: string;
  tickers: string[];
  userId?: number;
  source?: string;
};

type State = {
  followed: FollowedPortfolio[];
  follow: (input: FollowInput) => void;
  unfollow: (id: string) => void;
  unfollowUser: (userId: number) => void;
  rename: (id: string, label: string) => void;
  hasUserId: (userId: number) => boolean;
};

/**
 * Extract tickers and optional platform user id from a portfolio share link
 * or a plain comma/space separated string.
 */
export function parseShareInput(raw: string): ParsedShareInput {
  const input = raw.trim();
  if (!input) return { tickers: [], userId: null };
  let candidate = input;
  let userId: number | null = null;
  try {
    const url = new URL(input);
    const t = url.searchParams.get("t");
    if (t) candidate = t;
    const u = url.searchParams.get("u");
    if (u) {
      const parsed = Number.parseInt(u, 10);
      if (Number.isFinite(parsed) && parsed > 0) userId = parsed;
    }
  } catch {
    // Not a URL; treat the whole string as a ticker list.
  }
  const tickers = Array.from(
    new Set(
      candidate
        .split(/[\s,]+/)
        .map((t) => t.trim().toUpperCase())
        .filter(Boolean),
    ),
  );
  return { tickers, userId };
}

function makeId(): string {
  return `f_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

export const useFollowing = create<State>()(
  persist(
    (set, get) => ({
      followed: [],
      follow: ({ label, tickers, userId, source }) => {
        if (userId != null) {
          if (get().followed.some((f) => f.userId === userId)) return;
          const entry: FollowedPortfolio = {
            id: makeId(),
            label: (label?.trim() || "Investor").slice(0, 80),
            tickers: [],
            userId,
            source,
            addedAt: Date.now(),
          };
          set((state) => ({ followed: [entry, ...state.followed] }));
          return;
        }
        const clean = Array.from(
          new Set(tickers.map((t) => t.toUpperCase().trim()).filter(Boolean)),
        );
        if (clean.length === 0) return;
        const key = clean.slice().sort().join(",");
        if (get().followed.some((f) => !f.userId && f.tickers.slice().sort().join(",") === key)) {
          return;
        }
        const entry: FollowedPortfolio = {
          id: makeId(),
          label: (label?.trim() || `Portfolio · ${clean.length} tickers`).slice(0, 80),
          tickers: clean,
          source,
          addedAt: Date.now(),
        };
        set((state) => ({ followed: [entry, ...state.followed] }));
      },
      unfollow: (id) => {
        set((state) => ({ followed: state.followed.filter((f) => f.id !== id) }));
      },
      unfollowUser: (userId) => {
        set((state) => ({
          followed: state.followed.filter((f) => f.userId !== userId),
        }));
      },
      rename: (id, label) => {
        const trimmed = label.trim().slice(0, 80);
        set((state) => ({
          followed: state.followed.map((f) =>
            f.id === id ? { ...f, label: trimmed || f.label } : f,
          ),
        }));
      },
      hasUserId: (userId) => get().followed.some((f) => f.userId === userId),
    }),
    { name: "valueline:following" },
  ),
);
