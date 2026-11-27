import { Suspense } from "react";
import { notFound } from "next/navigation";
import { getStock, type StockDetail } from "@/lib/api";
import { readDemoJson } from "@/lib/demoServer";
import { StockSheetClient } from "@/components/StockSheetClient";
import { StockResultNavigator } from "@/components/StockResultNavigator";
import { StockFlipNavigator } from "@/components/StockFlipNavigator";
// The static demo export (NEXT_DEMO=1) prerenders recorded tickers instead.
export const dynamic = process.env.NEXT_DEMO === "1" ? "force-static" : "force-dynamic";

export default async function StockPage({
  params,
}: {
  params: { ticker: string };
}) {
  const ticker = params.ticker.toUpperCase();
  let data: StockDetail | null;
  if (process.env.NEXT_DEMO === "1") {
    // Static demo: read the recorded snapshot at build time.
    data = await readDemoJson<StockDetail>(`/api/stock/${encodeURIComponent(ticker)}`);
    if (!data) notFound();
  } else {
    try {
      data = await getStock(ticker);
    } catch (e: any) {
      if (e?.message?.includes("404")) notFound();
      throw e;
    }
  }

  return (
    <div className="space-y-6">
      <Suspense fallback={null}>
        <StockResultNavigator ticker={ticker} />
      </Suspense>
      <Suspense fallback={null}>
        <StockFlipNavigator ticker={ticker} />
      </Suspense>
      <StockSheetClient ticker={ticker} initialData={data} />

      <div className="mono text-center text-[10px] uppercase tracking-[0.22em] text-[var(--text-fade)]">
        Not investment advice
      </div>
    </div>
  );
}
