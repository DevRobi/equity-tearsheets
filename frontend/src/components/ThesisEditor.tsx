"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { FileText, X } from "lucide-react";

export function ThesisEditor({
  ticker,
  companyName,
  value,
  onChange,
  triggerClassName = "w-56",
}: {
  ticker: string;
  companyName?: string;
  value: string;
  onChange: (value: string) => void;
  triggerClassName?: string;
}) {
  const [open, setOpen] = useState(false);
  const hasThesis = value.trim().length > 0;

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const modal = (
    <div className="fixed inset-0 z-[100] flex items-center justify-center p-4">
      <button
        type="button"
        aria-label="Close thesis editor"
        className="absolute inset-0 cursor-default bg-black/55 backdrop-blur-xl"
        onClick={() => setOpen(false)}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={`thesis-editor-${ticker}`}
        className="relative z-10 w-full max-w-3xl overflow-hidden rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elev)] shadow-[0_36px_120px_rgba(0,0,0,0.72)]"
      >
        <div className="flex items-start justify-between gap-4 border-b border-[var(--border)] px-5 py-4">
          <div className="min-w-0">
            <div className="mono text-[10px] uppercase tracking-[0.18em] text-[var(--text-fade)]">
              Investment thesis
            </div>
            <div id={`thesis-editor-${ticker}`} className="mt-1 truncate text-lg font-medium text-white">
              {ticker}
              {companyName ? <span className="text-[var(--text-dim)]"> · {companyName}</span> : null}
            </div>
          </div>
          <button
            type="button"
            onClick={() => setOpen(false)}
            className="rounded-md p-1.5 text-[var(--text-dim)] hover:bg-[var(--bg-elev-2)] hover:text-white"
            aria-label="Close thesis editor"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-5">
          <textarea
            value={value}
            onChange={(event) => onChange(event.target.value)}
            placeholder="Write the numeric setup, key risks, and what would change your mind..."
            autoFocus
            className="min-h-[320px] w-full resize-y rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)] px-4 py-3 text-sm leading-6 text-white outline-none placeholder:text-[var(--text-ghost)] focus:border-brand-500"
          />
          <div className="mt-3 flex items-center justify-between text-xs text-[var(--text-fade)]">
            <span>{value.trim().length.toLocaleString()} characters</span>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-500"
            >
              Done
            </button>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`group flex items-start gap-2 rounded-md border px-3 py-2 text-left transition-colors ${triggerClassName} ${
          hasThesis
            ? "border-brand-500/40 bg-brand-500/10"
            : "border-[var(--border)] bg-[var(--bg-elev-2)] hover:border-[var(--border-strong)]"
        }`}
      >
        <FileText className={`mt-0.5 h-4 w-4 flex-shrink-0 ${hasThesis ? "text-brand-200" : "text-[var(--text-fade)]"}`} />
        <span className="min-w-0">
          <span className="block text-xs font-medium text-white">
            {hasThesis ? "Edit thesis" : "Add thesis"}
          </span>
          <span className="mt-0.5 line-clamp-2 block text-xs leading-snug text-[var(--text-fade)]">
            {hasThesis ? value : "Write the reason this stock belongs here."}
          </span>
        </span>
      </button>

      {open ? createPortal(modal, document.body) : null}
    </>
  );
}
