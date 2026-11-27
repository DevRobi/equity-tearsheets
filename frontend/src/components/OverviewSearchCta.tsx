"use client";

import { useEffect, useState } from "react";
import { ArrowRight, X } from "lucide-react";
import { TickerSearch } from "./TickerSearch";

export function OverviewSearchCta() {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="group inline-flex items-center gap-2 rounded-full bg-[#f7f3e8] px-5 py-3 text-sm font-medium text-[#10100d] transition duration-300 ease-smooth hover:bg-white"
      >
        Search ticker
        <ArrowRight className="h-4 w-4 transition-transform duration-300 ease-smooth group-hover:translate-x-0.5" />
      </button>

      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 px-4 backdrop-blur-md">
          <button
            type="button"
            aria-label="Close search"
            className="absolute inset-0 cursor-default"
            onClick={() => setOpen(false)}
          />
          <div className="relative w-full max-w-4xl rounded-2xl border border-white/15 bg-[#0b0b0a]/95 p-6 shadow-[0_40px_120px_rgba(0,0,0,0.65)] md:p-8">
            <div className="mb-5 flex items-center justify-between">
              <div className="mono text-[12px] uppercase tracking-[0.18em] text-white/60">
                Search ticker
              </div>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded-md p-1 text-white/60 hover:bg-white/10 hover:text-white"
                aria-label="Close"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mb-4 max-w-2xl text-sm text-white/65">
              Type a ticker or company name, then hit Enter to open the equity sheet.
            </p>
            <TickerSearch autoFocus />
          </div>
        </div>
      )}
    </>
  );
}
