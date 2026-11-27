/**
 * Thin fetch wrappers.  All calls go through the Next.js rewrite at /api/*
 * which proxies to the FastAPI backend. Keeping this centralized makes it
 * trivial to add auth headers, telemetry, or error handling later.
 */

export type StockDetail = {
  data_source?: "sec_edgar" | "yfinance_intl";
  data_source_detail?: string;
  statement_schema_version?: number;
  company: {
    ticker: string;
    cik: string;
    name: string;
    name_kr?: string | null;
    name_listing?: string | null;
    exchange: string | null;
    sic: string | null;
    sic_description: string | null;
    category: string | null;
    fiscal_year_end: string | null;
    website: string | null;
    ipo_date: string | null;
    country: string | null;
    logo: string | null;
    industry: string | null;
    sector: string | null;
    description: string | null;
    address: { street1?: string; city?: string; stateOrCountry?: string; zipCode?: string } | null;
    phone: string | null;
    ceo: string | null;
    employees: number | null;
    float_shares: number | null;
    float_pct: number | null;
    insiders_pct: number | null;
    institutions_pct: number | null;
    institutions_float_pct: number | null;
    institution_holders: number | null;
    insider_net_buy_6m: number | null;
    ex_dividend_date: string | null;
    dividend_yield_forward: number | null;
    dividend_yield_5y_avg: number | null;
    pe_median_4y: number | null;
    data_source?: "yfinance_intl";
    intl_region?: string;
    intl_region_label?: string;
  };
  quote: {
    price: number | null;
    change: number | null;
    change_percent: number | null;
    previous_close: number | null;
    day_high: number | null;
    day_low: number | null;
    day_open: number | null;
    timestamp: number | null;
    fifty_two_week_low: number | null;
    fifty_two_week_high: number | null;
  };
  metrics: any;
  quality: any;
  valuation: Record<string, never>;
  peers: string[];
  as_filed: AsFiled | null;
  updated_at: string;
};

export type AsFiled = {
  filing: {
    accession: string;
    accession_nodash: string;
    filing_date: string;
    primary_doc: string;
    form: string;
    archive_url: string;
  };
  statements: Record<string, RenderedStatement>;
};

export type RenderedStatement = {
  title: string;
  periods_label: string | null;
  unit_hint: string | null;
  periods: string[];
  lines: RenderedLine[];
};

export type RenderedLine = {
  label: string;
  concept: string | null;
  values: (number | null)[];
  is_total: boolean;
  is_abstract: boolean;
};

export type SearchResult = {
  ticker: string;
  cik: number;
  cik_str: string;
  name: string;
};

import { DEMO_MISSING_MSG, IS_DEMO } from "./demo";

// On the server, fetch() requires an absolute URL, so we resolve against the
// backend base. On the client, we keep relative URLs so Next.js's /api/*
// rewrite (see next.config.mjs) handles it.
function absolute(url: string): string {
  if (typeof window !== "undefined") return url;
  const base = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8001";
  return `${base}${url}`;
}

function isLocalBrowserHost(hostname: string): boolean {
  return (
    hostname === "localhost" ||
    hostname === "127.0.0.1" ||
    hostname === "::1" ||
    hostname.startsWith("192.168.") ||
    hostname.startsWith("10.") ||
    /^172\.(1[6-9]|2\d|3[0-1])\./.test(hostname)
  );
}

/** FastAPI direct calls are local/LAN only. Public tunnel hosts should use the Next proxy. */
export function browserApiBase(): string | null {
  if (typeof window === "undefined") return null;
  // Static demo: every call stays relative and is answered from the snapshot.
  if (IS_DEMO) return null;
  const { protocol, hostname } = window.location;
  if (!isLocalBrowserHost(hostname)) return null;
  if (process.env.NEXT_PUBLIC_API_BASE) return process.env.NEXT_PUBLIC_API_BASE;
  return `${protocol}//${hostname}:8001`;
}

/**
 * Prefer direct API locally. Public tunnel hosts use the same-origin Next route,
 * which proxies to FastAPI from the server instead of the visitor's machine.
 */
function screenerStreamUrl(search: string): string {
  const direct = browserApiBase();
  if (direct) return `${direct}/api/screener/stream?${search}`;
  return `/api/screener/stream?${search}`;
}

async function getJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(absolute(url), { cache: "no-store", ...init });
  if (!res.ok) {
    if (IS_DEMO && res.status === 404) throw new Error(DEMO_MISSING_MSG);
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }
  return (await res.json()) as T;
}

export function getStock(ticker: string, init?: RequestInit) {
  return getJson<StockDetail>(`/api/stock/${encodeURIComponent(ticker)}`, init);
}

type PriceSeries = { ticker: string; period: string; series: any[] };

// Price history is shared by the chart and the historical-ratios panel and
// re-requested on every tab/range switch. Keep each (ticker, period) answer for
// 10 minutes in memory, and share in-flight requests, so it's fetched once.
const PRICE_TTL_MS = 10 * 60 * 1000;
const priceCache = new Map<string, { at: number; promise: Promise<PriceSeries> }>();

export function getPrices(ticker: string, period = "5y"): Promise<PriceSeries> {
  const key = `${ticker.toUpperCase()}:${period}`;
  const hit = priceCache.get(key);
  if (hit && Date.now() - hit.at < PRICE_TTL_MS) return hit.promise;
  const promise = getJson<PriceSeries>(
    `/api/stock/${encodeURIComponent(ticker)}/prices?period=${period}`
  ).catch((err) => {
    priceCache.delete(key); // don't keep failures
    throw err;
  });
  priceCache.set(key, { at: Date.now(), promise });
  return promise;
}

export function search(query: string) {
  return getJson<{ query: string; results: SearchResult[] }>(
    `/api/search?q=${encodeURIComponent(query)}&limit=10`
  );
}

export function listStrategies(init?: RequestInit) {
  return getJson<{ strategies: any[] }>(`/api/screener/strategies`, init);
}

export function runScreener(
  params: Record<string, string | number | boolean | undefined>,
  init?: RequestInit,
) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    qs.append(k, String(v));
  }
  return getJson<any>(`/api/screener?${qs.toString()}`, init);
}

/** NDJSON stream from ``GET /api/screener/stream`` — same query params as ``runScreener``. */
export async function runScreenerStream(
  params: Record<string, string | number | boolean | undefined>,
  handlers: {
    onMeta?: (m: Record<string, unknown>) => void;
    onStatus?: (s: Record<string, unknown>) => void;
    onPass?: (row: Record<string, unknown>) => void;
    onProgress?: (p: { processed: number; total: number }) => void;
    onDone?: (d: { scanned_size: number; matches: number }) => void;
  },
  init?: RequestInit,
): Promise<void> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    qs.append(k, String(v));
  }
  const url = screenerStreamUrl(qs.toString());
  const res = await fetch(url, { cache: "no-store", ...init });
  if (!res.ok) {
    if (IS_DEMO && res.status === 404) {
      throw new Error(
        "This screen is not in the snapshot. Pick one of the saved strategies on the US (SEC) market and run it with its default filters.",
      );
    }
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }
  const reader = res.body?.getReader();
  if (!reader) throw new Error("Screener stream has no body");

  const decoder = new TextDecoder();
  let buf = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const lines = buf.split("\n");
    buf = lines.pop() ?? "";
    for (const line of lines) {
      if (!line.trim()) continue;
      let msg: Record<string, unknown>;
      try {
        msg = JSON.parse(line) as Record<string, unknown>;
      } catch {
        continue;
      }
      const t = msg.type;
      if (t === "status") handlers.onStatus?.(msg);
      else if (t === "meta") handlers.onMeta?.(msg);
      else if (t === "pass" && msg.row && typeof msg.row === "object")
        handlers.onPass?.(msg.row as Record<string, unknown>);
      else if (
        (t === "progress" || t === "heartbeat") &&
        typeof msg.processed === "number" &&
        typeof msg.total === "number"
      )
        handlers.onProgress?.({ processed: msg.processed, total: msg.total });
      else if (t === "done" && typeof msg.scanned_size === "number" && typeof msg.matches === "number")
        handlers.onDone?.({ scanned_size: msg.scanned_size, matches: msg.matches });
    }
  }
}

export function getWatchlist() {
  return getJson<{ tickers: string[] }>(`/api/watchlist`);
}

export async function setWatchlist(tickers: string[]) {
  const res = await fetch(`/api/watchlist`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tickers }),
  });
  if (!res.ok) throw new Error(`PUT watchlist failed: ${res.status}`);
  return (await res.json()) as { tickers: string[] };
}

export type SavedScreenDto = {
  id: string;
  label: string;
  params: Record<string, string | number | boolean | undefined>;
  rows: any[];
  startedAt: number;
  finishedAt: number | null;
  universeSize: number | null;
  scannedSize: number | null;
  savedAt: number;
};

export function getSavedScreens(init?: RequestInit) {
  return getJson<{ screens: SavedScreenDto[] }>(`/api/screens`, init);
}

export async function saveScreen(screen: SavedScreenDto) {
  const res = await fetch(absolute(`/api/screens`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(screen),
  });
  if (!res.ok) throw new Error(`POST saved screen failed: ${res.status}`);
  return (await res.json()) as { screen: SavedScreenDto; screens: SavedScreenDto[] };
}

export async function deleteSavedScreen(id: string) {
  const res = await fetch(absolute(`/api/screens/${encodeURIComponent(id)}`), {
    method: "DELETE",
  });
  if (!res.ok) throw new Error(`DELETE saved screen failed: ${res.status}`);
  return (await res.json()) as { screens: SavedScreenDto[] };
}

// --------------------------------------------------------------------------- //
// Auth + account
// --------------------------------------------------------------------------- //
export type AuthUser = {
  id: number;
  email: string;
  display_name: string | null;
  bio: string | null;
  created_at: string | null;
};

const AUTH_FETCH_TIMEOUT_MS = 20_000;

async function authedJson<T>(
  url: string,
  token: string | null,
  init?: RequestInit,
): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), AUTH_FETCH_TIMEOUT_MS);
  let res: Response;
  try {
    res = await fetch(absolute(url), {
      cache: "no-store",
      ...init,
      headers,
      signal: controller.signal,
    });
  } catch (e) {
    const err = e as Error;
    if (err.name === "AbortError") {
      throw new Error(
        "Request timed out — the API may be busy (e.g. Group screen running). Try again in a moment.",
      );
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body?.detail ?? detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail || `API ${res.status}`);
  }
  return (await res.json()) as T;
}

export function signup(email: string, password: string, displayName?: string) {
  return authedJson<{ token: string; user: AuthUser }>("/api/auth/signup", null, {
    method: "POST",
    body: JSON.stringify({ email, password, display_name: displayName || undefined }),
  });
}

export function login(email: string, password: string) {
  return authedJson<{ token: string; user: AuthUser }>("/api/auth/login", null, {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function fetchMe(token: string) {
  return authedJson<{ user: AuthUser }>("/api/auth/me", token);
}

export function updateMe(
  token: string,
  payload: { display_name?: string | null; bio?: string | null },
) {
  return authedJson<{ user: AuthUser }>("/api/auth/me", token, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export type WatchlistItemDto = {
  ticker: string;
  thesis: string | null;
  rating: number;
  tag: string | null;
  sort_order: number;
};
export type PositionDto = {
  ticker: string;
  shares: number;
  cost_basis: number | null;
  notes: string | null;
  thesis: string | null;
  rating: number;
  tag: string | null;
  added_at: number | null;
  added_price: number | null;
  sort_order?: number;
};

export type FollowedInvestorDto = {
  user: { id: number; display_name: string | null; email: string };
  positions: PositionDto[];
  followed_at: string | null;
};
export type ComparisonDto = { id: number; label: string; tickers: string[] };
export type CustomScreenDto = {
  id: number;
  label: string;
  market: string;
  params: Record<string, unknown>;
};

export const account = {
  getWatchlist: (token: string) =>
    authedJson<{ items: WatchlistItemDto[] }>("/api/account/watchlist", token),
  upsertWatchlist: (token: string, item: Partial<WatchlistItemDto> & { ticker: string }) =>
    authedJson<{ item: WatchlistItemDto }>("/api/account/watchlist", token, {
      method: "POST",
      body: JSON.stringify(item),
    }),
  replaceWatchlist: (token: string, tickers: string[]) =>
    authedJson<{ items: WatchlistItemDto[] }>("/api/account/watchlist", token, {
      method: "PUT",
      body: JSON.stringify({ tickers }),
    }),
  removeWatchlist: (token: string, ticker: string) =>
    authedJson<{ items: WatchlistItemDto[] }>(
      `/api/account/watchlist/${encodeURIComponent(ticker)}`,
      token,
      { method: "DELETE" },
    ),
  getPortfolio: (token: string) =>
    authedJson<{ positions: PositionDto[] }>("/api/account/portfolio", token),
  upsertPosition: (token: string, pos: PositionDto) =>
    authedJson<{ position: PositionDto }>("/api/account/portfolio", token, {
      method: "POST",
      body: JSON.stringify(pos),
    }),
  removePosition: (token: string, ticker: string) =>
    authedJson<{ positions: PositionDto[] }>(
      `/api/account/portfolio/${encodeURIComponent(ticker)}`,
      token,
      { method: "DELETE" },
    ),
  replacePortfolio: (token: string, positions: PositionDto[]) =>
    authedJson<{ positions: PositionDto[] }>("/api/account/portfolio", token, {
      method: "PUT",
      body: JSON.stringify({ positions }),
    }),
  getFollowing: (token: string) =>
    authedJson<{ following: FollowedInvestorDto[] }>("/api/account/following", token),
  followUser: (token: string, userId: number) =>
    authedJson<{ following: FollowedInvestorDto[] }>(
      `/api/account/following/${userId}`,
      token,
      { method: "POST" },
    ),
  unfollowUser: (token: string, userId: number) =>
    authedJson<{ following: FollowedInvestorDto[] }>(
      `/api/account/following/${userId}`,
      token,
      { method: "DELETE" },
    ),
  getComparisons: (token: string) =>
    authedJson<{ comparisons: ComparisonDto[] }>("/api/account/comparisons", token),
  createComparison: (token: string, label: string, tickers: string[]) =>
    authedJson<{ comparison: ComparisonDto }>("/api/account/comparisons", token, {
      method: "POST",
      body: JSON.stringify({ label, tickers }),
    }),
  deleteComparison: (token: string, id: number) =>
    authedJson<{ comparisons: ComparisonDto[] }>(
      `/api/account/comparisons/${id}`,
      token,
      { method: "DELETE" },
    ),
  getCustomScreens: (token: string) =>
    authedJson<{ screens: CustomScreenDto[] }>("/api/account/custom-screens", token),
  createCustomScreen: (
    token: string,
    payload: { label: string; market: string; params: Record<string, unknown> },
  ) =>
    authedJson<{ screen: CustomScreenDto }>("/api/account/custom-screens", token, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteCustomScreen: (token: string, id: number) =>
    authedJson<{ screens: CustomScreenDto[] }>(
      `/api/account/custom-screens/${id}`,
      token,
      { method: "DELETE" },
    ),
  getSavedScreens: (token: string) =>
    authedJson<{ screens: SavedScreenDto[] }>("/api/account/saved-screens", token),
  saveSavedScreen: (token: string, screen: SavedScreenDto) =>
    authedJson<{ screens: SavedScreenDto[] }>("/api/account/saved-screens", token, {
      method: "POST",
      body: JSON.stringify(screen),
    }),
  deleteSavedScreen: (token: string, id: string) =>
    authedJson<{ screens: SavedScreenDto[] }>(
      `/api/account/saved-screens/${encodeURIComponent(id)}`,
      token,
      { method: "DELETE" },
    ),
};

// --------------------------------------------------------------------------- //
// Materialized (pre-computed) screen results from the database
// --------------------------------------------------------------------------- //
export type ScreenResultSummary = {
  id: number;
  strategy: string;
  market: string;
  status: string;
  universe_size: number | null;
  scanned_size: number | null;
  match_count: number | null;
  error: string | null;
  started_at: string;
  finished_at: string | null;
};
export type ScreenResultDetail = ScreenResultSummary & {
  params: Record<string, unknown>;
  rows: any[];
};

export function getScreenResults(init?: RequestInit) {
  return getJson<{ runs: ScreenResultSummary[] }>(`/api/screen-results`, init);
}

export function getScreenResult(strategy: string, market: string) {
  return getJson<ScreenResultDetail>(
    `/api/screen-results/${encodeURIComponent(strategy)}/${encodeURIComponent(market)}`,
  );
}

export async function triggerScreenResult(strategy: string, market: string) {
  const res = await fetch(
    absolute(
      `/api/screen-results/${encodeURIComponent(strategy)}/${encodeURIComponent(market)}/run`,
    ),
    { method: "POST" },
  );
  if (!res.ok) throw new Error(`Trigger failed: ${res.status}`);
  return (await res.json()) as { status: string; strategy: string; market: string };
}

// --------------------------------------------------------------------------- //
// Scheduled screen job groups (cron / background materialization)
// --------------------------------------------------------------------------- //
export type ScreenJobPairDto = { strategy: string; market: string };
export type ScreenJobGroupDto = {
  id: string;
  name: string;
  description: string;
  pairs: ScreenJobPairDto[];
  pair_count: number;
};

export type ScreenJobsGroupsResponse = {
  group: ScreenJobGroupDto;
  groups: ScreenJobGroupDto[];
  active_group_id: string;
};

type ScreenJobsMutationResponse = ScreenJobsGroupsResponse & {
  ok?: boolean;
  added?: boolean;
};

export function getScreenJobGroups(init?: RequestInit) {
  return getJson<ScreenJobsGroupsResponse>("/api/screen-jobs/groups", init);
}

export function addScreenJobPair(groupId: string, strategy: string, market: string) {
  return getJson<ScreenJobsMutationResponse>(
    `/api/screen-jobs/groups/${encodeURIComponent(groupId)}/pairs`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strategy, market }),
    },
  );
}

export function removeScreenJobPair(groupId: string, strategy: string, market: string) {
  return getJson<ScreenJobsMutationResponse>(
    `/api/screen-jobs/groups/${encodeURIComponent(groupId)}/pairs/${encodeURIComponent(strategy)}/${encodeURIComponent(market)}`,
    { method: "DELETE" },
  );
}

export async function triggerScreenJobGroup(groupId: string) {
  const res = await fetch(absolute(`/api/screen-jobs/groups/${encodeURIComponent(groupId)}/run`), {
    method: "POST",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body?.detail ?? detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail || `Trigger group failed: ${res.status}`);
  }
  return (await res.json()) as {
    status: string;
    group_id: string;
    name: string;
    pair_count: number;
    pairs?: ScreenJobPairDto[];
  };
}

// --------------------------------------------------------------------------- //
// Superinvestors (SEC 13F portfolios)
// --------------------------------------------------------------------------- //
export type SuperinvestorSummary = {
  slug: string;
  name: string;
  manager: string;
  cik: string;
  blurb: string;
};
export type SuperinvestorHolding = {
  name: string;
  ticker: string | null;
  cusip: string | null;
  value: number;
  shares: number | null;
  weight: number;
};
export type SuperinvestorPortfolio = SuperinvestorSummary & {
  period?: string | null;
  filed?: string | null;
  form?: string | null;
  total_value?: number;
  holding_count?: number;
  error?: string;
  holdings: SuperinvestorHolding[];
};

export function listSuperinvestors(init?: RequestInit) {
  return getJson<{ investors: SuperinvestorSummary[]; refreshed_at: number | null }>(
    `/api/superinvestors`,
    init,
  );
}

export function getSuperinvestor(slug: string, init?: RequestInit) {
  return getJson<SuperinvestorPortfolio>(
    `/api/superinvestors/${encodeURIComponent(slug)}`,
    init,
  );
}

export async function refreshSuperinvestors(): Promise<{
  refreshed_at: number;
  investors: number;
  rebuilt: number;
}> {
  const res = await fetch(absolute(`/api/superinvestors/refresh`), {
    method: "POST",
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }
  return res.json();
}

// --------------------------------------------------------------------------- //
// Best ideas (pooled 13F conviction positions + NEW/ADD moves)
// --------------------------------------------------------------------------- //
export type BestIdeasManager = {
  slug: string;
  person: string;
  firm: string;
  group: string;
  cik: string | null;
  note: string;
  source: "13F" | "manual" | "none";
  period?: string | null;
  filed?: string | null;
  prior_period?: string | null;
  total_value?: number;
  holding_count?: number;
  position_count: number;
  source_note?: string;
  error?: string;
};
export type BestIdeasPosition = {
  manager: string;
  person: string;
  firm: string;
  period?: string | null;
  source?: string;
  ticker: string | null;
  name: string;
  issuer: string;
  cusip?: string;
  value: number | null;
  shares: number | null;
  weight: number;
  rank: number;
  status: "NEW" | "ADD" | "TRIM" | "HOLD" | null;
  share_change: number | null;
  prev_weight: number | null;
};
export type BestIdeasStock = {
  ticker: string | null;
  name: string;
  holder_count: number;
  total_weight: number;
  max_weight: number;
  total_value: number;
  holders: { manager: string; person: string; weight: number; status: string | null }[];
};
export type BestIdeas = {
  managers: BestIdeasManager[];
  positions: BestIdeasPosition[];
  by_stock: BestIdeasStock[];
  moves: BestIdeasPosition[];
  refreshed_at: number | null;
  manual_file: string;
};

export function getBestIdeas(init?: RequestInit) {
  return getJson<BestIdeas>(`/api/best-ideas`, init);
}

export async function refreshBestIdeas(): Promise<BestIdeas> {
  const res = await fetch(absolute(`/api/best-ideas/refresh`), { method: "POST", cache: "no-store" });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }
  return res.json();
}
