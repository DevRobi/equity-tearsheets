/**
 * Static "live snapshot" demo mode.
 *
 * Built with ``NEXT_DEMO=1`` (see next.config.mjs and scripts/build_demo.sh):
 * the app is exported as static files and every ``GET /api/...`` is answered
 * from a JSON file recorded from the real backend (scripts/record_demo.py).
 * Writes (login, refresh, watchlist edits, ...) are disabled.
 *
 * In a normal build ``IS_DEMO`` is ``false`` and everything here is inert.
 */

export const IS_DEMO = process.env.NEXT_PUBLIC_DEMO === "1";
export const DEMO_BASE_PATH = process.env.NEXT_PUBLIC_DEMO_BASE_PATH || "";
export const DEMO_DATE = process.env.NEXT_PUBLIC_DEMO_DATE || "";
export const DEMO_REPO_URL = "https://github.com/DevRobi/equity-tearsheets";
export const DEMO_TICKERS: string[] = (process.env.NEXT_PUBLIC_DEMO_TICKERS || "")
  .split(",")
  .map((t) => t.trim())
  .filter(Boolean);

/** Fake signed-in user so every page (the nav is login-gated) is reachable. */
export const DEMO_USER = {
  id: 0,
  email: "demo@example.com",
  display_name: "Demo visitor",
  bio: "Read-only visitor of the static snapshot.",
  created_at: null as string | null,
};
export const DEMO_TOKEN = "demo-snapshot";

export const DEMO_DISABLED_MSG = `Live snapshot from ${DEMO_DATE || "a recorded date"}: actions are disabled`;
export const DEMO_MISSING_MSG = "Not in this snapshot. This static demo only includes recorded data.";

/** Prefix an app-relative path with the demo basePath (for raw ``<a href>``). */
export function withBase(path: string): string {
  if (!IS_DEMO || !path.startsWith("/")) return path;
  return `${DEMO_BASE_PATH}${path}`;
}

export function isDemoTicker(ticker: string): boolean {
  return DEMO_TICKERS.includes(ticker.toUpperCase());
}

// --------------------------------------------------------------------------- //
// Snapshot filename scheme (mirrored exactly in scripts/record_demo.py)
// --------------------------------------------------------------------------- //
const SAFE = /^[A-Za-z0-9._-]$/;
const MAX_NAME = 120;

function escapePart(s: string): string {
  let out = "";
  for (const ch of s) {
    if (SAFE.test(ch)) {
      out += ch;
      continue;
    }
    for (const b of new TextEncoder().encode(ch)) {
      out += "~" + b.toString(16).toUpperCase().padStart(2, "0");
    }
  }
  return out;
}

function fnv1a(s: string): string {
  let h = 0x811c9dc5;
  for (const b of new TextEncoder().encode(s)) {
    h ^= b;
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h.toString(16).padStart(8, "0");
}

/**
 * Deterministic snapshot path (relative to ``demo-data/``) for an API path.
 *
 * ``/api/stock/COST/prices?period=5y`` -> ``stock/COST/prices__period~3D5y.json``
 *
 * Query params are decoded and sorted, so param order never matters. A file
 * name that would be too long is replaced by an FNV-1a hash of the canonical
 * request.
 */
export function demoFileFor(pathname: string, search: string): string {
  const rel = pathname.replace(/^\/api\//, "");
  const segs = rel
    .split("/")
    .filter(Boolean)
    .map((s) => {
      let d = s;
      try {
        d = decodeURIComponent(s);
      } catch {
        /* keep raw */
      }
      const e = escapePart(d);
      return e === "." || e === ".." ? e.replace(/\./g, "~2E") : e;
    });
  const pairs = Array.from(new URLSearchParams(search).entries()).sort((a, b) =>
    a[0] === b[0] ? (a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0) : a[0] < b[0] ? -1 : 1,
  );
  const canonicalQuery = pairs.map(([k, v]) => `${k}=${v}`).join("&");
  let last = segs.pop() || "index";
  if (canonicalQuery) last += "__" + escapePart(canonicalQuery);
  if (last.length > MAX_NAME) {
    last = "h_" + fnv1a(`${segs.join("/")}/${last}`);
  }
  return [...segs, last].join("/") + ".json";
}

/** Show the demo toast (rendered by ``DemoRuntime``). */
export function demoNotice(message: string): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent("deveniq-demo-notice", { detail: message }));
}

/**
 * In demo mode, returns true (and shows a notice) when ``ticker`` has no
 * recorded tear sheet, so callers can skip a navigation that would 404.
 */
export function demoBlocksTicker(ticker: string): boolean {
  if (!IS_DEMO || isDemoTicker(ticker)) return false;
  demoNotice(
    `${ticker.toUpperCase()} is not in this snapshot. Recorded tear sheets: ${DEMO_TICKERS.join(", ")}.`,
  );
  return true;
}
