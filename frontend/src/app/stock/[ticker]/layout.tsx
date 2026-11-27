import { readDemoTickers } from "@/lib/demoServer";

/**
 * Static demo export (``NEXT_DEMO=1``) needs every ticker page listed up front;
 * only recorded tickers exist there. In a normal build neither hook is
 * exported, so any ticker renders on demand exactly as before.
 */
const isDemo = process.env.NEXT_DEMO === "1";

export const dynamicParams = !isDemo;

export const generateStaticParams = isDemo
  ? async (): Promise<{ ticker: string }[]> =>
      (await readDemoTickers()).map((ticker) => ({ ticker }))
  : undefined;

export default function StockLayout({ children }: { children: React.ReactNode }) {
  return children;
}
