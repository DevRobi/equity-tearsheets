/** Prev/next navigation through tickers opened from screener or screen results. */

export type ScreenerResultNavContext = {
  tickers: string[];
  backHref: string;
  backLabel: string;
  updatedAt: number;
};

const STORAGE_PREFIX = "valueline:screener-nav:";

function storageKey(contextId: string) {
  return `${STORAGE_PREFIX}${contextId}`;
}

export function persistResultNavContext(
  contextId: string,
  ctx: Omit<ScreenerResultNavContext, "updatedAt">,
) {
  if (typeof sessionStorage === "undefined") return;
  const tickers = ctx.tickers
    .map((t) => String(t || "").trim().toUpperCase())
    .filter(Boolean);
  if (tickers.length === 0) return;
  const payload: ScreenerResultNavContext = { ...ctx, tickers, updatedAt: Date.now() };
  try {
    sessionStorage.setItem(storageKey(contextId), JSON.stringify(payload));
  } catch {
    /* quota or private mode */
  }
}

export function getResultNavContext(contextId: string): ScreenerResultNavContext | null {
  if (typeof sessionStorage === "undefined") return null;
  try {
    const raw = sessionStorage.getItem(storageKey(contextId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as ScreenerResultNavContext;
    if (!parsed?.tickers?.length) return null;
    return {
      ...parsed,
      tickers: parsed.tickers.map((t) => String(t).toUpperCase()),
    };
  } catch {
    return null;
  }
}

export function stockHref(ticker: string, contextId: string, index: number) {
  const t = encodeURIComponent(String(ticker).toUpperCase());
  const nav = encodeURIComponent(contextId);
  return `/stock/${t}?nav=${nav}&i=${index}`;
}

export function resolveNavIndex(
  tickers: string[],
  ticker: string,
  indexParam: string | null,
): number {
  const upper = ticker.toUpperCase();
  const fromTicker = tickers.indexOf(upper);
  if (indexParam != null && indexParam !== "") {
    const parsed = Number.parseInt(indexParam, 10);
    if (
      Number.isFinite(parsed) &&
      parsed >= 0 &&
      parsed < tickers.length &&
      tickers[parsed] === upper
    ) {
      return parsed;
    }
  }
  return fromTicker >= 0 ? fromTicker : 0;
}
