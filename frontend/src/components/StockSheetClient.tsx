"use client";

import { useEffect, useRef, useState } from "react";
import { getStock } from "@/lib/api";
import { TearSheet } from "@/components/TearSheet";
import { AsFiledStatements } from "@/components/AsFiledStatements";
import { CompanyBrief } from "@/components/CompanyBrief";
import { Reveal } from "@/components/Reveal";
import { IS_DEMO, withBase } from "@/lib/demo";

function localToday(): string {
  // YYYY-MM-DD in the viewer's timezone (matches the backend's date stamp).
  return new Date().toLocaleDateString("en-CA");
}

/**
 * Renders a tear sheet and, when the cached snapshot predates today, silently
 * refetches after the backend's stale-while-revalidate rebuild has had time to
 * land — so "Updated …" reflects today without blocking the instant first paint.
 */
export function StockSheetClient({ ticker, initialData }: { ticker: string; initialData: any }) {
  const [data, setData] = useState<any>(initialData);
  const dataRef = useRef<any>(initialData);
  dataRef.current = data;

  useEffect(() => {
    setData(initialData);
    dataRef.current = initialData;
    const updated = String(initialData?.updated_at || "");
    if (IS_DEMO || !updated || updated >= localToday()) return;

    let cancelled = false;
    const attempt = async () => {
      try {
        const fresh = await getStock(ticker);
        if (cancelled) return false;
        if (fresh?.updated_at && fresh.updated_at !== dataRef.current?.updated_at) {
          setData(fresh);
          return true;
        }
      } catch {
        // Background refresh not ready (or offline) — keep the cached sheet.
      }
      return false;
    };
    // The backend rebuild takes ~2-8s; try twice, then leave the cached sheet.
    const t1 = window.setTimeout(async () => {
      if (!(await attempt())) {
        const t2 = window.setTimeout(attempt, 20000);
        if (cancelled) window.clearTimeout(t2);
      }
    }, 8000);
    return () => {
      cancelled = true;
      window.clearTimeout(t1);
    };
  }, [ticker, initialData]);

  return (
    <>
      <TearSheet data={data} />

      {data.peers && data.peers.length > 0 ? (
        <Reveal delay={0.07}>
          <div className="card p-4">
            <div className="mb-2 text-[10px] font-mono uppercase tracking-[0.16em] text-[var(--text-dim)]">
              Similar Stocks
            </div>
            <div className="flex flex-wrap gap-1.5">
              {data.peers.slice(0, 12).map((p: string) => (
                <a
                  key={p}
                  href={withBase(`/stock/${p}`)}
                  className="mono rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)] px-2 py-0.5 text-xs hover:border-[var(--border-strong)]"
                >
                  {p}
                </a>
              ))}
            </div>
          </div>
        </Reveal>
      ) : null}

      {data.as_filed && (
        <Reveal>
          <AsFiledStatements data={data.as_filed} />
        </Reveal>
      )}

      <Reveal>
        <CompanyBrief company={data.company} />
      </Reveal>
    </>
  );
}
