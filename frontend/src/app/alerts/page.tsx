"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  BellOff,
  Edit3,
  Mail,
  Pause,
  Play,
  Plus,
  Trash2,
} from "lucide-react";
import { getStock, type StockDetail } from "@/lib/api";
import { alertReArmsAt, isAlertArmed, useAlerts, type StockAlert } from "@/lib/alerts";
import {
  ALERT_METRICS,
  ALERT_OPERATORS,
  evaluateAlert,
  formatMetricValue,
  formatThreshold,
  getAlertMetric,
  getPathValue,
  operatorPhrase,
  thresholdInputToStored,
  thresholdStoredToInput,
  thresholdSuffix,
  type AlertMetric,
  type AlertOperator,
} from "@/lib/alertMetrics";
import { useProfile } from "@/lib/profile";
import { cn } from "@/lib/cn";

type RowState =
  | { status: "loading" }
  | { status: "ready"; data: StockDetail }
  | { status: "error"; message: string };

type AlertFormState = {
  ticker: string;
  metricPath: string;
  operator: AlertOperator;
  threshold: string;
  emailEnabled: boolean;
};

const DEFAULT_FORM: AlertFormState = {
  ticker: "",
  metricPath: "metrics.valuation.pe_ttm",
  operator: "lte",
  threshold: "20",
  emailEnabled: false,
};

export default function AlertsPage() {
  const alerts = useAlerts((state) => state.alerts);
  const addAlert = useAlerts((state) => state.addAlert);
  const updateAlert = useAlerts((state) => state.updateAlert);
  const removeAlert = useAlerts((state) => state.removeAlert);
  const toggleAlert = useAlerts((state) => state.toggleAlert);
  const markTriggered = useAlerts((state) => state.markTriggered);
  const profile = useProfile((state) => state.profile);

  const [mounted, setMounted] = useState(false);
  const [form, setForm] = useState<AlertFormState>(DEFAULT_FORM);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rows, setRows] = useState<Record<string, RowState>>({});

  const alertTickers = useMemo(
    () => Array.from(new Set(alerts.map((alert) => alert.ticker))).sort(),
    [alerts],
  );
  const alertTickersKey = alertTickers.join("|");
  const notificationEmail = profile.notificationEmail || profile.email;

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted || alertTickers.length === 0) {
      setRows({});
      return;
    }

    const ac = new AbortController();
    setRows(Object.fromEntries(alertTickers.map((ticker) => [ticker, { status: "loading" }])));

    Promise.all(
      alertTickers.map(async (ticker) => {
        try {
          const data = await getStock(ticker, { signal: ac.signal });
          return [ticker, { status: "ready", data } satisfies RowState] as const;
        } catch (err: any) {
          if (ac.signal.aborted) return null;
          return [
            ticker,
            { status: "error", message: err?.message || "Data unavailable" } satisfies RowState,
          ] as const;
        }
      }),
    ).then((pairs) => {
      if (ac.signal.aborted) return;
      const next: Record<string, RowState> = {};
      for (const pair of pairs) {
        if (!pair) continue;
        next[pair[0]] = pair[1];
      }
      setRows(next);
    });

    return () => ac.abort();
  }, [alertTickers, alertTickersKey, mounted]);

  const evaluations = useMemo(() => {
    return Object.fromEntries(
      alerts.map((alert) => {
        const metric = getAlertMetric(alert.metricPath);
        const row = rows[alert.ticker];
        const value = row?.status === "ready" ? getPathValue(row.data, alert.metricPath) : undefined;
        const triggered =
          row?.status === "ready"
            ? evaluateAlert(value, alert.operator, alert.threshold)
            : null;
        return [
          alert.id,
          {
            metric,
            row,
            value,
            triggered,
          },
        ];
      }),
    );
  }, [alerts, rows]);

  // Fire when the condition is met and the alert is armed (out of cooldown).
  // The hourly AlertsWatcher does the same app-wide; this catches it live while
  // the page is open.
  useEffect(() => {
    for (const alert of alerts) {
      const evaluation = evaluations[alert.id];
      if (alert.enabled && evaluation?.triggered === true && isAlertArmed(alert)) {
        markTriggered(alert.id);
      }
    }
  }, [alerts, evaluations, markTriggered]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    const metric = getAlertMetric(form.metricPath);
    const threshold = thresholdInputToStored(form.threshold, metric);
    const ticker = form.ticker.toUpperCase().trim();
    if (!ticker) {
      setError("Ticker is required.");
      return;
    }
    if (threshold == null) {
      setError("Threshold must be a number.");
      return;
    }

    const payload = {
      ticker,
      metricPath: form.metricPath,
      operator: form.operator,
      threshold,
      emailEnabled: form.emailEnabled,
      enabled: true,
    };

    if (editingId) {
      updateAlert(editingId, { ...payload, lastTriggeredAt: null });
    } else {
      addAlert(payload);
    }

    setForm({ ...DEFAULT_FORM, emailEnabled: profile.emailNotifications });
    setEditingId(null);
  }

  function editAlert(alert: StockAlert) {
    const metric = getAlertMetric(alert.metricPath);
    setEditingId(alert.id);
    setError(null);
    setForm({
      ticker: alert.ticker,
      metricPath: alert.metricPath,
      operator: alert.operator,
      threshold: thresholdStoredToInput(alert.threshold, metric),
      emailEnabled: alert.emailEnabled,
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function cancelEdit() {
    setEditingId(null);
    setError(null);
    setForm({ ...DEFAULT_FORM, emailEnabled: profile.emailNotifications });
  }

  if (!mounted) return null;

  const triggeredCount = alerts.filter((alert) => evaluations[alert.id]?.triggered === true).length;
  const activeCount = alerts.filter((alert) => alert.enabled).length;

  return (
    <div className="space-y-8 animate-rise">
      <div>
        <h1 className="display text-4xl leading-[1.05] tracking-tight-2 md:text-5xl">
          Set event-based notifications for your positions
        </h1>
        <div className="hairline mt-8" />
      </div>

      <div className="flex flex-col gap-5">
        <section className="card overflow-hidden order-2">
          <div className="card-head justify-between">
            <span>{editingId ? "Edit alert" : "New alert"}</span>
            {editingId ? (
              <button
                type="button"
                onClick={cancelEdit}
                className="text-[10px] text-[var(--text-fade)] hover:text-white"
              >
                Cancel
              </button>
            ) : null}
          </div>
          <form onSubmit={submit} className="space-y-4 p-5">
            <div className="grid gap-3 md:grid-cols-[110px_minmax(0,1.3fr)_minmax(0,1fr)_100px_auto_auto] md:items-end">
            <Field label="Ticker">
              <input
                value={form.ticker}
                onChange={(event) =>
                  setForm((current) => ({ ...current, ticker: event.target.value.toUpperCase() }))
                }
                placeholder="AAPL"
                className="field-input select-panel"
              />
            </Field>

            <Field label="Metric">
              <select
                value={form.metricPath}
                onChange={(event) => {
                  const nextMetric = getAlertMetric(event.target.value);
                  setForm((current) => ({
                    ...current,
                    metricPath: event.target.value,
                    threshold: thresholdStoredToInput(
                      thresholdInputToStored(current.threshold, getAlertMetric(current.metricPath)),
                      nextMetric,
                    ),
                  }));
                }}
                className="field-input"
              >
                {groupMetrics(ALERT_METRICS).map((group) => (
                  <optgroup key={group.section} label={group.section}>
                    {group.options.map((metric) => (
                      <option key={metric.path} value={metric.path}>
                        {metric.label}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </Field>

              <Field label="Condition">
                <select
                  value={form.operator}
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      operator: event.target.value as AlertOperator,
                    }))
                  }
                  className="field-input select-panel"
                >
                  {ALERT_OPERATORS.map((operator) => (
                    <option key={operator.value} value={operator.value}>
                      {operator.label}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label={`Threshold ${thresholdSuffix(getAlertMetric(form.metricPath))}`}>
                <input
                  value={form.threshold}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, threshold: event.target.value }))
                  }
                  inputMode="decimal"
                  placeholder="20"
                  className="field-input"
                />
              </Field>
              <Field label="Email">
                <label
                  className="flex h-[42px] cursor-pointer items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] px-3"
                  title={
                    notificationEmail
                      ? `Destination: ${notificationEmail}`
                      : "Set a notification email in Profile."
                  }
                >
                  <input
                    type="checkbox"
                    checked={form.emailEnabled}
                    onChange={(event) =>
                      setForm((current) => ({ ...current, emailEnabled: event.target.checked }))
                    }
                    className="h-4 w-4 accent-white"
                  />
                  <span className="text-sm text-white">Notify</span>
                </label>
              </Field>
              <button
                type="submit"
                className="inline-flex h-[42px] items-center justify-center gap-2 rounded-lg bg-white px-6 text-sm font-medium text-black transition-colors duration-300 ease-smooth hover:bg-white/90"
              >
                <Plus className="h-4 w-4" />
                {editingId ? "Save" : "Create"}
              </button>
            </div>

            {error ? <div className="text-sm text-red-300">{error}</div> : null}
          </form>
        </section>

          <section className="order-1 grid grid-cols-1 gap-px overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--border)] md:grid-cols-4">
            <Stat value={String(alerts.length)} label="Total alerts" />
            <Stat value={String(activeCount)} label="Active" />
            <Stat value={String(triggeredCount)} label="Currently triggered" />
            <Stat value={notificationEmail ? "Ready" : "No email"} label="Email placeholder" />
          </section>

          <section className="card overflow-hidden order-3">
            <div className="card-head">
              <span>All alerts</span>
            </div>

            {alerts.length === 0 ? (
              <div className="p-12 text-center">
                <div className="eyebrow">No alerts</div>
                <p className="mt-4 text-sm text-[var(--text-dim)]">
                  Create your first alert with a ticker, metric, condition, and threshold.
                </p>
              </div>
            ) : (
              <div>
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-[var(--text-dim)]">
                      <Th>Alert</Th>
                      <Th align="right">Current</Th>
                      <Th align="right">Threshold</Th>
                      <Th>Status</Th>
                      <Th>Email</Th>
                      <Th align="right" />
                    </tr>
                  </thead>
                  <tbody>
                    {alerts.map((alert) => (
                      <AlertRow
                        key={alert.id}
                        alert={alert}
                        evaluation={evaluations[alert.id]}
                        notificationEmail={notificationEmail}
                        onEdit={() => editAlert(alert)}
                        onRemove={() => removeAlert(alert.id)}
                        onToggle={() => toggleAlert(alert.id)}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
      </div>
    </div>
  );
}

function AlertRow({
  alert,
  evaluation,
  notificationEmail,
  onEdit,
  onRemove,
  onToggle,
}: {
  alert: StockAlert;
  evaluation?: {
    metric: AlertMetric;
    row?: RowState;
    value: unknown;
    triggered: boolean | null;
  };
  notificationEmail: string;
  onEdit: () => void;
  onRemove: () => void;
  onToggle: () => void;
}) {
  const metric = evaluation?.metric ?? getAlertMetric(alert.metricPath);
  const phrase = operatorPhrase(alert.operator);
  const status = statusFor(alert, evaluation?.row, evaluation?.triggered ?? null);

  return (
    <tr className="border-b border-[var(--border)] hover:bg-[var(--bg-elev-2)]/60">
      <Td>
        <div className="flex items-start gap-3">
          <button
            type="button"
            onClick={onToggle}
            className="mt-1 rounded-md p-1 text-[var(--text-fade)] hover:bg-white/10 hover:text-white"
            title={alert.enabled ? "Pause alert" : "Resume alert"}
          >
            {alert.enabled ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          </button>
          <div>
            <Link href={`/stock/${alert.ticker}`} className="mono font-semibold text-white hover:text-brand-300">
              {alert.ticker}
            </Link>
            <div className="mt-1 text-[var(--text-dim)]">
              {metric.label} {phrase} {formatThreshold(alert.threshold, metric)}
            </div>
            <div className="mono mt-1 text-[9px] uppercase tracking-[0.14em] text-[var(--text-fade)]">
              {metric.section}
            </div>
            {alert.lastTriggeredAt && (
              <div className="mt-1 text-[11px] text-[var(--text-dim)]">
                Last triggered {fmtAlertTime(alert.lastTriggeredAt)}
                {(() => {
                  const reArm = alertReArmsAt(alert);
                  return reArm ? (
                    <span className="text-[var(--text-fade)]"> · re-arms {fmtAlertTime(reArm)}</span>
                  ) : null;
                })()}
              </div>
            )}
          </div>
        </div>
      </Td>
      <Td align="right">{currentValueLabel(evaluation)}</Td>
      <Td align="right">{formatThreshold(alert.threshold, metric)}</Td>
      <Td>
        <span className={cn("badge", status.className)}>{status.label}</span>
      </Td>
      <Td>
        <div className="flex items-center gap-1.5 text-[var(--text-dim)]">
          {alert.emailEnabled ? (
            <Mail className="h-3.5 w-3.5 shrink-0 text-emerald-300" />
          ) : (
            <BellOff className="h-3.5 w-3.5 shrink-0 text-[var(--text-fade)]" />
          )}
          <span className="truncate text-xs" title={alert.emailEnabled ? notificationEmail || "Profile email needed" : "Off"}>
            {alert.emailEnabled
              ? notificationEmail || "Profile email needed"
              : "Off"}
          </span>
        </div>
      </Td>
      <Td align="right">
        <div className="flex justify-end gap-1">
          <button
            type="button"
            onClick={onEdit}
            className="rounded p-1 text-[var(--text-fade)] hover:bg-[var(--bg-elev-2)] hover:text-white"
            title="Edit"
          >
            <Edit3 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={onRemove}
            className="rounded p-1 text-[var(--text-fade)] hover:bg-[var(--bg-elev-2)] hover:text-red-400"
            title="Delete"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </Td>
    </tr>
  );
}

function currentValueLabel(evaluation: AlertRowPropsEvaluation | undefined) {
  if (!evaluation?.row || evaluation.row.status === "loading") return "Loading...";
  if (evaluation.row.status === "error") return "Unavailable";
  return formatMetricValue(evaluation.value, evaluation.metric);
}

type AlertRowPropsEvaluation = {
  metric: AlertMetric;
  row?: RowState;
  value: unknown;
  triggered: boolean | null;
};

function fmtAlertTime(ts: number): string {
  return new Date(ts).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function statusFor(alert: StockAlert, row: RowState | undefined, triggered: boolean | null) {
  if (!alert.enabled) return { label: "Paused", className: "" };
  // In cooldown: fired recently, not yet re-armed.
  if (alert.lastTriggeredAt && alertReArmsAt(alert)) {
    return { label: "Triggered", className: "border-emerald-800 text-emerald-300" };
  }
  if (!row || row.status === "loading") return { label: "Checking", className: "" };
  if (row.status === "error") return { label: "No data", className: "border-red-800 text-red-300" };
  if (triggered === true) return { label: "Triggered", className: "border-emerald-800 text-emerald-300" };
  if (triggered === false) return { label: "Watching", className: "border-sky-800 text-sky-300" };
  return { label: "No value", className: "" };
}

function groupMetrics(metrics: AlertMetric[]) {
  const grouped = new Map<string, AlertMetric[]>();
  for (const metric of metrics) {
    grouped.set(metric.section, [...(grouped.get(metric.section) ?? []), metric]);
  }
  return Array.from(grouped.entries()).map(([section, options]) => ({ section, options }));
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mono mb-2 block text-[10px] uppercase tracking-[0.16em] text-[var(--text-fade)]">
        {label}
      </span>
      {children}
    </label>
  );
}

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="bg-black p-5">
      <div className="display text-3xl tracking-tight-2 text-white">{value}</div>
      <div className="mono mt-2 text-[10px] uppercase tracking-[0.16em] text-[var(--text-fade)]">
        {label}
      </div>
    </div>
  );
}

function Th({
  children,
  align,
}: {
  children?: React.ReactNode;
  align?: "left" | "right";
}) {
  return (
    <th
      className={`px-2 py-2 ${align === "right" ? "text-right" : "text-left"} text-[10px] uppercase tracking-wider`}
    >
      {children}
    </th>
  );
}

function Td({ children, align }: { children: React.ReactNode; align?: "left" | "right" }) {
  return (
    <td className={`tnum px-2 py-2.5 align-top ${align === "right" ? "text-right" : "text-left"}`}>
      {children}
    </td>
  );
}
