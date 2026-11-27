import { readFile } from "node:fs/promises";
import path from "node:path";
import { demoFileFor } from "./demo";

/**
 * Build-time reader for the recorded demo snapshot (``NEXT_DEMO=1`` only).
 * The snapshot lives in ``frontend/demo-data/`` (written by scripts/record_demo.py).
 */
export const DEMO_DATA_DIR = path.join(process.cwd(), "demo-data");

export async function readDemoJson<T>(apiPath: string, search = ""): Promise<T | null> {
  try {
    const raw = await readFile(path.join(DEMO_DATA_DIR, demoFileFor(apiPath, search)), "utf8");
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}

export async function readDemoTickers(): Promise<string[]> {
  const m = await readDemoJson<{ tickers?: { ticker: string }[] }>("/api/_manifest");
  return (m?.tickers ?? []).map((t) => t.ticker);
}
