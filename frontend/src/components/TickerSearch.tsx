"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Search } from "lucide-react";
import { search, type SearchResult } from "@/lib/api";
import { demoBlocksTicker } from "@/lib/demo";

export function TickerSearch({
  autoFocus = false,
  onSelect,
}: {
  autoFocus?: boolean;
  onSelect?: (ticker: string, result?: SearchResult) => void;
}) {
  const [q, setQ] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [open, setOpen] = useState(false);
  const [hi, setHi] = useState(0);
  const router = useRouter();
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (q.trim().length < 1) {
      setResults([]);
      return;
    }
    let cancelled = false;
    const t = setTimeout(async () => {
      try {
        const r = await search(q);
        if (!cancelled) {
          setResults(r.results);
          setOpen(true);
          setHi(0);
        }
      } catch {
        if (!cancelled) setResults([]);
      }
    }, 120);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [q]);

  useEffect(() => {
    function onDoc(e: MouseEvent) {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  function go(ticker: string, result?: SearchResult) {
    const normalized = ticker.toUpperCase();
    setOpen(false);
    setQ("");
    if (onSelect) {
      onSelect(normalized, result);
      return;
    }
    if (demoBlocksTicker(normalized)) return;
    router.push(`/stock/${normalized}`);
  }

  return (
    <div className="relative" ref={ref}>
      <div className="group flex items-center gap-2.5 rounded-full border border-[var(--border)] bg-white/[0.02] px-4 py-2 transition-colors duration-300 ease-smooth focus-within:border-[var(--border-strong)] focus-within:bg-white/[0.04] hover:border-[var(--border-strong)]">
        <Search className="h-3.5 w-3.5 text-[var(--text-fade)] transition-colors duration-300 ease-smooth group-focus-within:text-white" />
        <input
          autoFocus={autoFocus}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onFocus={() => q && setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setHi((h) => Math.min(h + 1, results.length - 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setHi((h) => Math.max(h - 1, 0));
            } else if (e.key === "Enter") {
              e.preventDefault();
              const pick = results[hi] || results[0];
              if (pick) go(pick.ticker, pick);
              else if (q.trim()) go(q.trim());
            } else if (e.key === "Escape") {
              setOpen(false);
            }
          }}
          placeholder="Search ticker or company"
          className="flex-1 bg-transparent text-[13px] outline-none placeholder:text-[var(--text-fade)]"
        />
        <kbd className="hidden font-mono text-[10px] text-[var(--text-fade)] md:block">
          ↵
        </kbd>
      </div>
      {open && results.length > 0 && (
        <div className="dropdown-panel absolute left-0 right-0 top-full z-50 mt-2 max-h-[400px] overflow-auto rounded-lg p-1">
          {results.map((r, i) => (
            <button
              key={r.ticker}
              onMouseEnter={() => setHi(i)}
              onClick={() => go(r.ticker, r)}
              className={`flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2.5 text-left text-sm transition-colors duration-200 ease-smooth ${
                i === hi ? "bg-white/[0.06] text-white" : "text-[var(--text-dim)]"
              }`}
            >
              <span className="mono font-medium tracking-wide text-white">
                {r.ticker}
              </span>
              <span className="ml-3 flex-1 truncate text-[var(--text-dim)]">
                {r.name}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
