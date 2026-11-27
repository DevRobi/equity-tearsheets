"use client";

import { useEffect, useState } from "react";
import {
  DEMO_BASE_PATH,
  DEMO_DATE,
  DEMO_DISABLED_MSG,
  DEMO_MISSING_MSG,
  DEMO_REPO_URL,
  DEMO_USER,
  IS_DEMO,
  demoBlocksTicker,
  demoFileFor,
  isDemoTicker,
} from "@/lib/demo";

/**
 * Demo-only runtime: answers ``/api/*`` from the recorded snapshot, blocks
 * writes, guards links to tickers that were not recorded, and renders the
 * snapshot banner. Renders nothing (and installs nothing) in a normal build.
 */

// Per-user endpoints never come from the recording: the demo user owns nothing.
const SYNTHETIC: Record<string, unknown> = {
  "auth/me": { user: DEMO_USER },
  watchlist: { tickers: [] },
  screens: { screens: [] },
  "account/watchlist": { items: [] },
  "account/portfolio": { positions: [] },
  "account/following": { following: [] },
  "account/comparisons": { comparisons: [] },
  "account/custom-screens": { screens: [] },
  "account/saved-screens": { screens: [] },
};

type Manifest = { recorded_at?: string; tickers?: { ticker: string; name: string }[] };
let manifestPromise: Promise<Manifest> | null = null;

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function apiPathOf(url: URL): string | null {
  const prefixes = [`${DEMO_BASE_PATH}/api/`, "/api/"];
  const sameOrigin = url.origin === window.location.origin;
  for (const p of prefixes) {
    if (url.pathname.startsWith(p)) {
      // Relative (same-origin) calls, or absolute calls to the local backend.
      if (sameOrigin || p === "/api/") return "/api/" + url.pathname.slice(p.length);
    }
  }
  return null;
}

function installDemoFetch(): void {
  const w = window as unknown as { __deveniqDemoFetch?: boolean };
  if (w.__deveniqDemoFetch) return;
  w.__deveniqDemoFetch = true;
  const realFetch = window.fetch.bind(window);
  const dataBase = `${DEMO_BASE_PATH}/demo-data/`;

  const loadManifest = () => {
    if (!manifestPromise) {
      manifestPromise = realFetch(`${dataBase}_manifest.json`)
        .then((r) => (r.ok ? r.json() : {}))
        .catch(() => ({}));
    }
    return manifestPromise;
  };

  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const rawUrl =
      typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    let url: URL;
    try {
      url = new URL(rawUrl, window.location.href);
    } catch {
      return realFetch(input, init);
    }
    // Next prefetches every visible <Link>; tear sheets that were not recorded
    // have no page, so answer their RSC payload quietly instead of a 404.
    // (Clicks on those links are intercepted by installLinkGuard.)
    const stockPrefix = `${DEMO_BASE_PATH}/stock/`;
    if (url.origin === window.location.origin && url.pathname.startsWith(stockPrefix)) {
      const ticker = decodeURIComponent(
        url.pathname.slice(stockPrefix.length).replace(/\/.*$/, "").replace(/\.txt$/, ""),
      );
      if (ticker && !isDemoTicker(ticker)) {
        return new Response("", { status: 200, headers: { "Content-Type": "text/plain" } });
      }
    }

    const apiPath = apiPathOf(url);
    if (!apiPath) return realFetch(input, init);

    const method = (
      init?.method || (typeof input === "object" && "method" in input ? input.method : "GET")
    ).toUpperCase();
    if (method !== "GET" && method !== "HEAD") {
      throw new Error(DEMO_DISABLED_MSG);
    }

    const key = apiPath.replace(/^\/api\//, "").replace(/\/$/, "");
    if (key in SYNTHETIC) return jsonResponse(SYNTHETIC[key]);

    if (key === "search") {
      const q = (url.searchParams.get("q") || "").trim().toLowerCase();
      const limit = Number(url.searchParams.get("limit") || 10);
      const m = await loadManifest();
      const results = (m.tickers || [])
        .filter((t) => q && (t.ticker.toLowerCase().includes(q) || t.name.toLowerCase().includes(q)))
        .sort((a, b) => Number(!a.ticker.toLowerCase().startsWith(q)) - Number(!b.ticker.toLowerCase().startsWith(q)))
        .slice(0, limit)
        .map((t) => ({ ticker: t.ticker, cik: 0, cik_str: "", name: t.name }));
      return jsonResponse({ query: q, results });
    }

    const file = demoFileFor(apiPath, url.search);
    const res = await realFetch(dataBase + file, { signal: init?.signal ?? undefined });
    if (res.ok) return res;
    return jsonResponse({ detail: DEMO_MISSING_MSG, demo_missing: true }, 404);
  };
}

function installLinkGuard(): void {
  const stockPrefix = `${DEMO_BASE_PATH}/stock/`;
  document.addEventListener(
    "click",
    (e) => {
      const a = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!a) return;
      let url: URL;
      try {
        url = new URL(a.href, window.location.href);
      } catch {
        return;
      }
      if (url.origin !== window.location.origin || !url.pathname.startsWith(stockPrefix)) return;
      const ticker = decodeURIComponent(url.pathname.slice(stockPrefix.length).replace(/\/.*$/, ""));
      if (ticker && demoBlocksTicker(ticker)) {
        e.preventDefault();
        e.stopPropagation();
      }
    },
    true,
  );
}

if (IS_DEMO && typeof window !== "undefined") {
  installDemoFetch();
  installLinkGuard();
}

export function DemoRuntime() {
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!IS_DEMO) return;
    let timer: number | undefined;
    const onNotice = (e: Event) => {
      setNotice(String((e as CustomEvent).detail || ""));
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setNotice(null), 5000);
    };
    window.addEventListener("deveniq-demo-notice", onNotice);
    return () => {
      window.removeEventListener("deveniq-demo-notice", onNotice);
      window.clearTimeout(timer);
    };
  }, []);

  if (!IS_DEMO) return null;
  const repo = DEMO_REPO_URL.replace(/^https:\/\//, "");
  return (
    <>
      <div className="relative z-50 border-b border-amber-400/30 bg-amber-500/10 px-4 py-1.5 text-center text-[12px] text-amber-100">
        Live snapshot of my local app, data as of {DEMO_DATE}. Code:{" "}
        <a href={DEMO_REPO_URL} className="underline hover:text-white" target="_blank" rel="noopener noreferrer">
          {repo}
        </a>
      </div>
      {notice ? (
        <div
          role="status"
          className="fixed bottom-6 left-1/2 z-[60] max-w-lg -translate-x-1/2 rounded-lg border border-amber-400/40 bg-black/90 px-4 py-2.5 text-center text-[13px] text-amber-100 shadow-lg"
        >
          {notice}
        </div>
      ) : null}
    </>
  );
}
