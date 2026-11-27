"use client";

import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import {
  account,
  deleteSavedScreen,
  getSavedScreens,
  saveScreen,
  type SavedScreenDto,
} from "./api";
import { useAuth } from "./auth";

export type SavedScreen = {
  id: string;
  label: string;
  params: Record<string, string | number | boolean | undefined>;
  rows: any[];
  /** Full match count when rows were truncated for storage. */
  matchCount?: number | null;
  startedAt: number;
  finishedAt: number | null;
  universeSize: number | null;
  scannedSize: number | null;
  savedAt: number;
};

type SaveInput = Omit<SavedScreen, "savedAt">;

// Whole-universe runs can match ~9k rows (>20MB) — localStorage holds ~5MB
// total, so saved snapshots keep the top rows and remember the real count.
const MAX_SAVED_ROWS = 1500;

function capScreen(screen: SavedScreen): SavedScreen {
  if (!Array.isArray(screen.rows) || screen.rows.length <= MAX_SAVED_ROWS) return screen;
  return {
    ...screen,
    matchCount: screen.matchCount ?? screen.rows.length,
    rows: screen.rows.slice(0, MAX_SAVED_ROWS),
  };
}

/** localStorage that never throws — quota overruns degrade to memory-only. */
const safeLocalStorage = {
  getItem: (key: string): string | null => {
    try {
      return window.localStorage.getItem(key);
    } catch {
      return null;
    }
  },
  setItem: (key: string, value: string): void => {
    try {
      window.localStorage.setItem(key, value);
    } catch {
      // QuotaExceededError etc. — keep state in memory; server copy persists.
    }
  },
  removeItem: (key: string): void => {
    try {
      window.localStorage.removeItem(key);
    } catch {
      /* ignore */
    }
  },
};

type State = {
  screens: SavedScreen[];
  saveRun: (screen: SaveInput) => void;
  removeScreen: (id: string) => void;
  hydrateFromServer: () => Promise<void>;
};

function sortScreens(screens: SavedScreen[]) {
  return [...screens].sort((a, b) => b.savedAt - a.savedAt);
}

function authToken(): string | null {
  try {
    return useAuth.getState().token;
  } catch {
    return null;
  }
}

export const useSavedScreens = create<State>()(
  persist(
    (set, get) => ({
      screens: [],
      saveRun: (screen) => {
        if (get().screens.some((saved) => saved.id === screen.id)) return;
        const saved: SavedScreen = capScreen({ ...screen, savedAt: Date.now() });
        set((state) => ({
          screens: [saved, ...state.screens].slice(0, 60),
        }));
        const token = authToken();
        if (token) {
          void account.saveSavedScreen(token, saved as SavedScreenDto).catch(() => {});
        } else {
          void saveScreen(saved as SavedScreenDto).catch(() => {});
        }
      },
      removeScreen: (id) => {
        set((state) => ({
          screens: state.screens.filter((screen) => screen.id !== id),
        }));
        const token = authToken();
        if (token) {
          void account.deleteSavedScreen(token, id).catch(() => {});
        } else {
          void deleteSavedScreen(id).catch(() => {});
        }
      },
      hydrateFromServer: async () => {
        const token = authToken();
        if (token) {
          // Logged in: account is the source of truth. Push any local-only
          // screens up first so nothing saved while signed out is lost.
          let serverScreens: SavedScreen[] = [];
          try {
            serverScreens = (await account.getSavedScreens(token)).screens as SavedScreen[];
          } catch {
            return;
          }
          const serverIds = new Set(serverScreens.map((s) => s.id));
          const localOnly = get().screens.filter((s) => !serverIds.has(s.id));
          for (const screen of localOnly) {
            try {
              await account.saveSavedScreen(token, screen as SavedScreenDto);
            } catch {
              /* ignore individual push failures */
            }
          }
          const merged = new Map<string, SavedScreen>();
          for (const screen of serverScreens) merged.set(screen.id, capScreen(screen));
          for (const screen of localOnly) merged.set(screen.id, capScreen(screen));
          set({ screens: sortScreens(Array.from(merged.values())).slice(0, 60) });
          return;
        }

        // Anonymous: fall back to the shared single-user server store.
        const r = await getSavedScreens();
        const byId = new Map<string, SavedScreen>();
        for (const screen of get().screens) byId.set(screen.id, capScreen(screen));
        for (const screen of r.screens) byId.set(screen.id, capScreen(screen));
        set({ screens: sortScreens(Array.from(byId.values())).slice(0, 60) });
      },
    }),
    {
      name: "valueline:saved-screens",
      storage: createJSONStorage(() => safeLocalStorage),
    },
  ),
);

// Re-sync whenever the auth token changes (login / logout), so the Screens
// tab reflects the right account without a manual refresh.
if (typeof window !== "undefined") {
  let lastToken = useAuth.getState().token;
  useAuth.subscribe((state) => {
    if (state.token !== lastToken) {
      lastToken = state.token;
      void useSavedScreens.getState().hydrateFromServer().catch(() => {});
    }
  });
}
