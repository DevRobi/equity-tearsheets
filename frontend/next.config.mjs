import { readFileSync } from "node:fs";

// ``NEXT_DEMO=1 next build`` produces the static "live snapshot" demo
// (out/, served under /demo/tearsheets on GitHub Pages). Every /api/* GET is
// answered from the recorded JSON in demo-data/ (see src/lib/demo.ts and
// scripts/record_demo.py). Without NEXT_DEMO the config is unchanged.
const isDemo = process.env.NEXT_DEMO === "1";
const DEMO_BASE_PATH = "/demo/tearsheets";

function demoEnv() {
  let manifest = {};
  try {
    manifest = JSON.parse(readFileSync(new URL("./demo-data/_manifest.json", import.meta.url), "utf8"));
  } catch {
    console.warn("[demo] demo-data/_manifest.json missing: run scripts/record_demo.py first");
  }
  return {
    NEXT_PUBLIC_DEMO: "1",
    NEXT_PUBLIC_DEMO_BASE_PATH: DEMO_BASE_PATH,
    NEXT_PUBLIC_DEMO_DATE: manifest.recorded_at || "",
    NEXT_PUBLIC_DEMO_TICKERS: (manifest.tickers || []).map((t) => t.ticker).join(","),
  };
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Dev rewrites to the FastAPI backend default to a 30s proxy timeout otherwise,
  // which kills long-running requests (e.g. full-universe SEC screeners taking an hour or more).
  experimental: {
    proxyTimeout: 86_400_000, // ms (24h; effectively unlimited for interactive screeners)
    // Tree-shake big barrel libraries per-route so dev compiles (and prod
    // bundles) only the icons actually used, not the whole ~1k-icon set.
    optimizePackageImports: ["lucide-react"],
  },
  async rewrites() {
    const apiBase =
      process.env.API_BASE_URL ||
      process.env.NEXT_PUBLIC_API_BASE ||
      "http://127.0.0.1:8001";
    // ``/api/screener/stream`` is handled by ``app/api/screener/stream/route.ts`` (chunked proxy).
    return [
      {
        source: "/api/:path((?!screener/stream).*)",
        destination: `${apiBase}/api/:path`,
      },
    ];
  },
};

if (isDemo) {
  delete nextConfig.rewrites; // static export: no server, no proxy
  Object.assign(nextConfig, {
    output: "export",
    basePath: DEMO_BASE_PATH,
    assetPrefix: DEMO_BASE_PATH,
    trailingSlash: true, // GitHub Pages serves /stock/COST/ as stock/COST/index.html
    images: { unoptimized: true },
    env: demoEnv(),
  });
}

export default nextConfig;
