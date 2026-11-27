"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, HelpCircle, XCircle } from "lucide-react";

type Status = "ok" | "warn" | "fail" | "unknown";

export type DataQuality = {
  status: Exclude<Status, "unknown">;
  summary: string;
  counts: Record<Status, number>;
  checks: { id: string; label: string; status: Status; detail: string }[];
};

const STATUS_META: Record<Status, { icon: typeof CheckCircle2; cls: string; word: string }> = {
  ok: { icon: CheckCircle2, cls: "text-emerald-300", word: "OK" },
  warn: { icon: AlertTriangle, cls: "text-amber-300", word: "Check" },
  fail: { icon: XCircle, cls: "text-red-300", word: "Don't trust" },
  unknown: { icon: HelpCircle, cls: "text-[var(--text-fade)]", word: "n/a" },
};

const ORDER: Record<Status, number> = { fail: 0, warn: 1, unknown: 2, ok: 3 };

export function DataQualityBadge({ dq }: { dq: DataQuality | null | undefined }) {
  if (!dq) return null;
  const meta = STATUS_META[dq.status];
  const Icon = meta.icon;
  return (
    <span
      className={`mono inline-flex items-center gap-1 rounded border border-[var(--border)] px-1.5 py-0.5 text-[9px] uppercase tracking-[0.1em] ${meta.cls}`}
      title={dq.summary}
    >
      <Icon className="h-3 w-3" aria-hidden />
      Data: {meta.word}
    </span>
  );
}

export function DataQualityPanel({ dq }: { dq: DataQuality | null | undefined }) {
  const [showAll, setShowAll] = useState(false);
  if (!dq) return null;
  const sorted = [...dq.checks].sort((a, b) => ORDER[a.status] - ORDER[b.status]);
  const flagged = sorted.filter((c) => c.status === "warn" || c.status === "fail");
  const visible = showAll || !flagged.length ? sorted : flagged;

  return (
    <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-elev)]">
      <div className="mono flex items-center justify-between border-b border-[var(--border)] px-3 py-1.5 text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)]">
        <span>Data quality</span>
        <DataQualityBadge dq={dq} />
      </div>
      <div className="px-3 pt-2 text-[10px] text-[var(--text-dim)]">{dq.summary}</div>
      <ul className="divide-y divide-[var(--border-faint)] px-3 py-1">
        {visible.map((c) => {
          const meta = STATUS_META[c.status];
          const Icon = meta.icon;
          return (
            <li key={c.id} className="flex gap-2 py-1.5 text-[10px] leading-snug">
              <Icon className={`mt-[1px] h-3.5 w-3.5 shrink-0 ${meta.cls}`} aria-label={meta.word} />
              <div className="min-w-0">
                <div className="text-white">{c.label}</div>
                <div className="text-[var(--text-fade)]">{c.detail}</div>
              </div>
            </li>
          );
        })}
      </ul>
      {flagged.length && flagged.length < sorted.length ? (
        <button
          type="button"
          onClick={() => setShowAll((s) => !s)}
          className="mono w-full border-t border-[var(--border-faint)] px-3 py-1.5 text-left text-[9px] uppercase tracking-[0.1em] text-[var(--text-fade)] hover:text-white"
        >
          {showAll ? "Show flagged only" : `Show all ${sorted.length} checks`}
        </button>
      ) : null}
    </div>
  );
}
