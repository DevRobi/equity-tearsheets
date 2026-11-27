"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { AlertOperator } from "./alertMetrics";

export type StockAlert = {
  id: string;
  ticker: string;
  metricPath: string;
  operator: AlertOperator;
  threshold: number;
  emailEnabled: boolean;
  enabled: boolean;
  createdAt: number;
  updatedAt: number;
  lastTriggeredAt: number | null;
};

export type AlertInput = {
  ticker: string;
  metricPath: string;
  operator: AlertOperator;
  threshold: number;
  emailEnabled: boolean;
  enabled?: boolean;
};

/**
 * After an alert fires it stays silent for a week, then re-arms automatically.
 * So a condition that's met for days only notifies once, and a fresh crossing a
 * week later notifies again.
 */
export const ALERT_COOLDOWN_MS = 7 * 24 * 60 * 60 * 1000;

/** Default cadence for background condition checks. */
export const ALERT_CHECK_INTERVAL_MS = 60 * 60 * 1000;

/** True when an alert is eligible to fire (enabled and out of its cooldown). */
export function isAlertArmed(alert: StockAlert, now: number = Date.now()): boolean {
  if (!alert.enabled) return false;
  if (alert.lastTriggeredAt == null) return true;
  return now - alert.lastTriggeredAt >= ALERT_COOLDOWN_MS;
}

/** When a cooled-down alert will resume checking, or null if it's already armed. */
export function alertReArmsAt(alert: StockAlert): number | null {
  if (alert.lastTriggeredAt == null) return null;
  const at = alert.lastTriggeredAt + ALERT_COOLDOWN_MS;
  return at > Date.now() ? at : null;
}

type State = {
  alerts: StockAlert[];
  addAlert: (input: AlertInput) => void;
  updateAlert: (id: string, patch: Partial<AlertInput & Pick<StockAlert, "lastTriggeredAt">>) => void;
  removeAlert: (id: string) => void;
  toggleAlert: (id: string) => void;
  markTriggered: (id: string, timestamp?: number) => void;
};

export const useAlerts = create<State>()(
  persist(
    (set) => ({
      alerts: [],
      addAlert: (input) => {
        const now = Date.now();
        const ticker = input.ticker.toUpperCase().trim();
        if (!ticker || !Number.isFinite(input.threshold)) return;
        set((state) => ({
          alerts: [
            {
              id: makeId(),
              ticker,
              metricPath: input.metricPath,
              operator: input.operator,
              threshold: input.threshold,
              emailEnabled: input.emailEnabled,
              enabled: input.enabled ?? true,
              createdAt: now,
              updatedAt: now,
              lastTriggeredAt: null,
            },
            ...state.alerts,
          ],
        }));
      },
      updateAlert: (id, patch) => {
        set((state) => ({
          alerts: state.alerts.map((alert) =>
            alert.id === id
              ? {
                  ...alert,
                  ...patch,
                  ticker: patch.ticker ? patch.ticker.toUpperCase().trim() : alert.ticker,
                  updatedAt: Date.now(),
                }
              : alert,
          ),
        }));
      },
      removeAlert: (id) => {
        set((state) => ({
          alerts: state.alerts.filter((alert) => alert.id !== id),
        }));
      },
      toggleAlert: (id) => {
        set((state) => ({
          alerts: state.alerts.map((alert) =>
            alert.id === id
              ? { ...alert, enabled: !alert.enabled, updatedAt: Date.now() }
              : alert,
          ),
        }));
      },
      markTriggered: (id, timestamp = Date.now()) => {
        set((state) => ({
          alerts: state.alerts.map((alert) =>
            alert.id === id && alert.lastTriggeredAt !== timestamp
              ? { ...alert, lastTriggeredAt: timestamp }
              : alert,
          ),
        }));
      },
    }),
    { name: "valueline:alerts" },
  ),
);

function makeId() {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `alert-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}
