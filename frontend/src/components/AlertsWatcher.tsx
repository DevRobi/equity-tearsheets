"use client";

import { useEffect, useRef } from "react";
import { getStock } from "@/lib/api";
import {
  ALERT_CHECK_INTERVAL_MS,
  isAlertArmed,
  useAlerts,
} from "@/lib/alerts";
import { evaluateAlert, getPathValue } from "@/lib/alertMetrics";

/**
 * Background alert checker. Mounted once at the app root, it re-evaluates every
 * enabled, armed alert against fresh equity-sheet data on the hour (and on load,
 * and whenever alerts change). An alert fires at most once, then stays silent
 * for a week before re-arming (see ALERT_COOLDOWN_MS) — so a persistently-met
 * condition won't notify every hour.
 *
 * Note: this runs only while the app is open in a browser; there is no
 * server-side 24/7 checker (alerts live in localStorage).
 */
export function AlertsWatcher() {
  const alerts = useAlerts((s) => s.alerts);
  const markTriggered = useAlerts((s) => s.markTriggered);
  // Throttle per-ticker fetches so rapid alert edits don't hammer the API.
  const lastFetch = useRef<Map<string, number>>(new Map());
  const running = useRef(false);

  // Signature changes only when an alert's identity/config (not unrelated state)
  // changes, so editing a threshold re-checks but a cosmetic update doesn't loop.
  const signature = alerts
    .map((a) => `${a.id}:${a.enabled}:${a.ticker}:${a.metricPath}:${a.operator}:${a.threshold}:${a.lastTriggeredAt}`)
    .join("|");

  useEffect(() => {
    let cancelled = false;

    const runCheck = async () => {
      if (running.current) return;
      running.current = true;
      try {
        const now = Date.now();
        const live = useAlerts.getState().alerts;
        const armed = live.filter((a) => isAlertArmed(a, now));
        const tickers = Array.from(new Set(armed.map((a) => a.ticker)));
        for (const ticker of tickers) {
          if (cancelled) return;
          // Skip tickers fetched very recently (within a quarter of the interval).
          const prev = lastFetch.current.get(ticker) ?? 0;
          if (now - prev < ALERT_CHECK_INTERVAL_MS / 4) continue;
          let data: unknown;
          try {
            data = await getStock(ticker);
            lastFetch.current.set(ticker, Date.now());
          } catch {
            continue;
          }
          // Re-read state each iteration; fire only alerts still armed.
          for (const a of useAlerts.getState().alerts) {
            if (a.ticker !== ticker || !isAlertArmed(a)) continue;
            const value = getPathValue(data, a.metricPath);
            if (evaluateAlert(value, a.operator, a.threshold) === true) {
              markTriggered(a.id, Date.now());
            }
          }
        }
      } finally {
        running.current = false;
      }
    };

    void runCheck();
    const id = window.setInterval(() => void runCheck(), ALERT_CHECK_INTERVAL_MS);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [signature, markTriggered]);

  return null;
}
