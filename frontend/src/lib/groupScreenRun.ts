/** Group screen batch run — local dismiss + server status sync. */

export const GROUP_SCREEN_ID = "group_screen";

const DISMISS_KEY = "valueline:group-screen-run-dismissed";

export type GroupRunStatus = {
  status: "idle" | "running" | "complete" | "failed";
  group_id?: string;
  group_name?: string;
  started_at?: string;
  finished_at?: string | null;
  pair_count?: number;
  completed_count?: number;
  pairs?: Array<{
    strategy: string;
    market: string;
    done?: boolean;
    error?: string | null;
  }>;
  current?: { strategy: string; market: string } | null;
  current_market?: {
    market: string;
    pairs: Array<{ strategy: string; market: string }>;
  } | null;
};

export function getDismissedStartedAt(): string | null {
  if (typeof localStorage === "undefined") return null;
  try {
    return localStorage.getItem(DISMISS_KEY);
  } catch {
    return null;
  }
}

export function setDismissedStartedAt(startedAt: string | null) {
  if (typeof localStorage === "undefined") return;
  try {
    if (startedAt) localStorage.setItem(DISMISS_KEY, startedAt);
    else localStorage.removeItem(DISMISS_KEY);
  } catch {
    /* ignore */
  }
}

export function shouldShowBanner(status: GroupRunStatus): boolean {
  if (status.status === "idle" || !status.started_at || !status.pairs?.length) {
    return false;
  }
  // Always visible while scans are in progress — cannot dismiss early.
  if (status.status === "running") return true;
  return getDismissedStartedAt() !== status.started_at;
}

export function canDismissBanner(status: GroupRunStatus): boolean {
  return status.status === "complete" || status.status === "failed";
}

const MARKET_LABELS: Record<string, string> = {
  sec: "US (SEC)",
  kr: "Korea",
  jp: "Japan",
  ca: "Canada",
  eu: "Europe",
};

export function marketLabel(market: string) {
  return MARKET_LABELS[market] ?? market.toUpperCase();
}

export function prettyStrategy(slug: string) {
  return slug.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function pairLabel(
  pair: { strategy: string; market: string },
  strategyNames?: Map<string, string>,
) {
  const name = strategyNames?.get(pair.strategy) ?? prettyStrategy(pair.strategy);
  return `${name} · ${marketLabel(pair.market)}`;
}
