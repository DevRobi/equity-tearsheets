"use client";

import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { runScreenerStream } from "./api";
import { useSavedScreens } from "./savedScreens";

// Persistence budget: keep the latest runs viewable across reloads / re-logins
// without blowing the ~5MB localStorage quota.
const MAX_PERSISTED_JOBS = 12;
const MAX_PERSISTED_ROWS = 800;

const safeJobStorage = {
  getItem: (k: string) => {
    try {
      return window.localStorage.getItem(k);
    } catch {
      return null;
    }
  },
  setItem: (k: string, v: string) => {
    try {
      window.localStorage.setItem(k, v);
    } catch {
      /* quota exceeded — keep runs in memory only */
    }
  },
  removeItem: (k: string) => {
    try {
      window.localStorage.removeItem(k);
    } catch {
      /* ignore */
    }
  },
};

export type ScreenerJobStatus = "running" | "done" | "error";

export type ScreenerJob = {
  id: string;
  label: string;
  params: Record<string, string | number | boolean | undefined>;
  status: ScreenerJobStatus;
  rows: any[];
  error: string | null;
  startedAt: number;
  finishedAt: number | null;
  universeSize: number | null;
  scannedSize: number | null;
  /** Latest progress from streaming scan (completed ticker resolutions). */
  processed: number | null;
  scanTotal: number | null;
  /** Set while the KRX / regional listing is loading on the server. */
  statusMessage: string | null;
  /** Full match count at completion (rows may be truncated for storage). */
  matchCount: number | null;
};

type State = {
  jobs: ScreenerJob[];
  activeJobId: string | null;
  startJob: (
    label: string,
    params: Record<string, string | number | boolean | undefined>,
  ) => string;
  setActiveJob: (id: string) => void;
  removeJob: (id: string) => void;
  clearFinished: () => void;
};

const abortByJobId = new Map<string, AbortController>();

function makeId() {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

function sortScreenerRows(rows: any[]): any[] {
  return [...rows].sort((a, b) => String(a.ticker || "").localeCompare(String(b.ticker || "")));
}

export const useScreenerJobs = create<State>()(
  persist(
    (set, get) => ({
  jobs: [],
  activeJobId: null,
  startJob: (label, params) => {
    const id = makeId();
    const ac = new AbortController();
    abortByJobId.set(id, ac);

    const job: ScreenerJob = {
      id,
      label,
      params,
      status: "running",
      rows: [],
      error: null,
      startedAt: Date.now(),
      finishedAt: null,
      universeSize: null,
      scannedSize: null,
      processed: null,
      scanTotal: null,
      statusMessage: "Connecting…",
      matchCount: null,
    };

    set((state) => ({
      jobs: [job, ...state.jobs].slice(0, 24),
      activeJobId: state.activeJobId ?? id,
    }));

    let passBuffer: Record<string, unknown>[] = [];
    let passFlushTimer: number | null = null;
    const flushPasses = () => {
      if (passFlushTimer != null) {
        window.clearTimeout(passFlushTimer);
        passFlushTimer = null;
      }
      if (!passBuffer.length) return;
      const batch = passBuffer;
      passBuffer = [];
      set((state) => ({
        jobs: state.jobs.map((existing) => {
          if (existing.id !== id) return existing;
          const byTicker = new Map<string, any>(
            existing.rows.map((r: any) => [String(r.ticker), r]),
          );
          for (const row of batch) byTicker.set(String(row.ticker), row);
          return {
            ...existing,
            rows: sortScreenerRows([...byTicker.values()]),
          };
        }),
      }));
    };

    void (async () => {
      try {
        await runScreenerStream(
          params,
          {
            onStatus: (s) => {
              const msg = typeof s.message === "string" ? s.message : null;
              if (!msg) return;
              set((state) => ({
                jobs: state.jobs.map((existing) =>
                  existing.id === id ? { ...existing, statusMessage: msg } : existing,
                ),
              }));
            },
            onMeta: (m) => {
              const us = m.universe_size;
              const ss = m.scanned_size;
              set((state) => ({
                jobs: state.jobs.map((existing) =>
                  existing.id === id
                    ? {
                        ...existing,
                        universeSize: typeof us === "number" ? us : existing.universeSize,
                        scannedSize: typeof ss === "number" ? ss : existing.scannedSize,
                        // Footer waits on processed/scanTotal; meta already knows slice size.
                        scanTotal:
                          typeof ss === "number" ? ss : existing.scanTotal,
                        processed:
                          existing.processed ??
                          (typeof ss === "number" ? 0 : null),
                        statusMessage: null,
                      }
                    : existing,
                ),
              }));
            },
            onProgress: ({ processed, total }) => {
              set((state) => ({
                jobs: state.jobs.map((existing) =>
                  existing.id === id
                    ? { ...existing, processed, scanTotal: total }
                    : existing,
                ),
              }));
            },
            onPass: (row) => {
              // DB-backed screens stream thousands of rows in well under a
              // second — updating state per row would dedup + re-sort + render
              // once per match (quadratic). Buffer and flush on a short timer.
              passBuffer.push(row);
              if (passFlushTimer == null) {
                passFlushTimer = window.setTimeout(flushPasses, 120);
              }
            },
            onDone: ({ scanned_size }) => {
              flushPasses();
              set((state) => ({
                jobs: state.jobs.map((existing) =>
                  existing.id === id
                    ? {
                        ...existing,
                        status: "done",
                        finishedAt: Date.now(),
                        scannedSize: scanned_size,
                        processed: scanned_size,
                        scanTotal: scanned_size,
                        // True total, preserved even if rows get truncated for storage.
                        matchCount: existing.rows.length,
                      }
                    : existing,
                ),
              }));
              const finished = get().jobs.find((existing) => existing.id === id);
              if (finished) {
                useSavedScreens.getState().saveRun({
                  id: finished.id,
                  label: finished.label,
                  params: finished.params,
                  rows: finished.rows,
                  startedAt: finished.startedAt,
                  finishedAt: finished.finishedAt,
                  universeSize: finished.universeSize,
                  scannedSize: scanned_size,
                });
              }
            },
          },
          { signal: ac.signal },
        );
      } catch (error: unknown) {
        const name =
          typeof error === "object" && error !== null ? (error as { name?: string }).name : "";
        if (name === "AbortError") return;
        let message =
          typeof error === "object" && error !== null && "message" in error
            ? String((error as Error).message)
            : "Screener failed";
        if (message === "Failed to fetch") {
          const base =
            typeof window !== "undefined"
              ? `${window.location.protocol}//${window.location.hostname}:8001`
              : "http://127.0.0.1:8001";
          message =
            `Could not reach the screener API at ${base}. ` +
            "Start the backend (uvicorn on port 8001) and allow that port through any firewall.";
        }
        set((state) => ({
          jobs: state.jobs.map((existing) =>
            existing.id === id
              ? {
                  ...existing,
                  status: "error",
                  error: message,
                  finishedAt: Date.now(),
                }
              : existing,
          ),
        }));
      } finally {
        abortByJobId.delete(id);
      }
    })();

    return id;
  },
  setActiveJob: (id) => set({ activeJobId: id }),
  removeJob: (id) => {
    abortByJobId.get(id)?.abort();
    abortByJobId.delete(id);
    const nextJobs = get().jobs.filter((job) => job.id !== id);
    const activeJobId = get().activeJobId === id ? nextJobs[0]?.id ?? null : get().activeJobId;
    set({ jobs: nextJobs, activeJobId });
  },
  clearFinished: () => {
    const jobs = get().jobs.filter((job) => job.status === "running");
    set({ jobs, activeJobId: jobs[0]?.id ?? null });
  },
    }),
    {
      name: "valueline:screener-jobs",
      storage: createJSONStorage(() => safeJobStorage),
      // Persist the latest runs as viewable snapshots: cap count + rows, and drop
      // transient connection state.
      partialize: (state) => ({
        activeJobId: state.activeJobId,
        jobs: state.jobs.slice(0, MAX_PERSISTED_JOBS).map((job) => ({
          ...job,
          rows: job.rows.length > MAX_PERSISTED_ROWS ? job.rows.slice(0, MAX_PERSISTED_ROWS) : job.rows,
          matchCount: job.matchCount ?? job.rows.length,
          statusMessage: null,
        })),
      }),
      // A run that was mid-stream when the tab closed can't resume — its live
      // stream is gone. Restore it as a finished snapshot of what it captured.
      onRehydrateStorage: () => (state) => {
        if (!state) return;
        state.jobs = state.jobs.map((job) =>
          job.status === "running"
            ? {
                ...job,
                status: "done",
                finishedAt: job.finishedAt ?? Date.now(),
                statusMessage: null,
                matchCount: job.matchCount ?? job.rows.length,
              }
            : job,
        );
        if (state.activeJobId && !state.jobs.some((j) => j.id === state.activeJobId)) {
          state.activeJobId = state.jobs[0]?.id ?? null;
        }
      },
    },
  ),
);
