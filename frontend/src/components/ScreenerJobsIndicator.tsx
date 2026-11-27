"use client";

import Link from "next/link";
import { Loader2 } from "lucide-react";
import { useScreenerJobs } from "@/lib/screenerJobs";
import { cn } from "@/lib/cn";

/** Global hint that screen runs continue while you browse stock pages. */
export function ScreenerJobsIndicator() {
  const jobs = useScreenerJobs((s) => s.jobs);
  const running = jobs.filter((j) => j.status === "running").length;
  const done = jobs.filter((j) => j.status === "done").length;
  const errored = jobs.filter((j) => j.status === "error").length;

  if (jobs.length === 0) return null;

  const bits: string[] = [];
  if (running) bits.push(`${running} running`);
  if (done) bits.push(`${done} done`);
  if (errored) bits.push(`${errored} failed`);

  return (
    <Link
      href="/screener"
      title="Screener runs are independent of stock pages — open to view or switch results"
      className={cn(
        "flex min-w-0 max-w-[220px] items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)] px-2.5 py-1 text-[11px] transition-colors",
        "text-[var(--text-dim)] hover:border-[var(--border-strong)] hover:text-white",
        "shrink-0",
      )}
    >
      {running > 0 ? (
        <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-brand-300" aria-hidden />
      ) : null}
      <span className="truncate font-mono uppercase tracking-[0.12em]">
        Screens{bits.length ? ` · ${bits.join(" · ")}` : ""}
      </span>
    </Link>
  );
}
