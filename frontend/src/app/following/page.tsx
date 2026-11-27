"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Trash2, Plus } from "lucide-react";
import { useFollowing, parseShareInput } from "@/lib/following";
import { getStock, type StockDetail, account, type FollowedInvestorDto } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import { useAuth } from "@/lib/auth";
import { FollowedPortfolioTable, positionsFromApi } from "@/components/FollowedPortfolioTable";

export default function FollowingPage() {
  return (
    <Suspense fallback={null}>
      <FollowingInner />
    </Suspense>
  );
}

function investorLabel(user: FollowedInvestorDto["user"]) {
  return user.display_name?.trim() || user.email.split("@")[0] || `User ${user.id}`;
}

function FollowingInner() {
  const sp = useSearchParams();
  const { token, user: me } = useAuth();
  const { followed, follow, unfollow, unfollowUser, rename, hasUserId } = useFollowing();
  const [mounted, setMounted] = useState(false);
  const [linkInput, setLinkInput] = useState("");
  const [nameInput, setNameInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [quotes, setQuotes] = useState<Record<string, StockDetail | null>>({});
  const [platformFollowing, setPlatformFollowing] = useState<FollowedInvestorDto[]>([]);
  const [loadingFollowing, setLoadingFollowing] = useState(false);

  const loadPlatformFollowing = useCallback(async () => {
    if (!token) {
      setPlatformFollowing([]);
      return;
    }
    setLoadingFollowing(true);
    try {
      const { following } = await account.getFollowing(token);
      setPlatformFollowing(following);
    } catch {
      setPlatformFollowing([]);
    } finally {
      setLoadingFollowing(false);
    }
  }, [token]);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted) return;
    void loadPlatformFollowing();
  }, [mounted, loadPlatformFollowing]);

  // Prefill the form from a share link, e.g. /following?u=2 or ?t=AAPL&u=2&name=Foo
  useEffect(() => {
    if (!mounted) return;
    const t = sp.get("t");
    if (t && !linkInput) setLinkInput(t);
    const u = sp.get("u");
    if (u && !linkInput) setLinkInput(`${window.location.origin}/portfolio?u=${u}`);
    const name = sp.get("name");
    if (name && !nameInput) setNameInput(name);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mounted, sp]);

  // Auto-follow from ?u= when signed in
  useEffect(() => {
    if (!mounted || !token) return;
    const u = sp.get("u");
    if (!u) return;
    const userId = Number.parseInt(u, 10);
    if (!Number.isFinite(userId) || userId <= 0 || userId === me?.id) return;
    if (hasUserId(userId)) return;
    void (async () => {
      try {
        const { following } = await account.followUser(token, userId);
        setPlatformFollowing(following);
        const target = following.find((f) => f.user.id === userId);
        follow({
          label: sp.get("name") || (target ? investorLabel(target.user) : undefined),
          tickers: [],
          userId,
          source: `portfolio?u=${userId}`,
        });
      } catch {
        /* ignore */
      }
    })();
  }, [mounted, token, sp, me?.id, hasUserId, follow]);

  const localOnly = useMemo(
    () => followed.filter((f) => f.userId == null),
    [followed],
  );

  const platformUserIds = useMemo(
    () => new Set(platformFollowing.map((f) => f.user.id)),
    [platformFollowing],
  );

  const staleLocalPlatform = useMemo(
    () => followed.filter((f) => f.userId != null && !platformUserIds.has(f.userId)),
    [followed, platformUserIds],
  );

  const allTickers = useMemo(() => {
    const set = new Set<string>();
    for (const f of localOnly) for (const t of f.tickers) set.add(t);
    return Array.from(set);
  }, [localOnly]);
  const tickersKey = allTickers.join("|");

  useEffect(() => {
    if (!mounted || allTickers.length === 0) {
      setQuotes({});
      return;
    }
    let cancelled = false;
    Promise.all(
      allTickers.map(async (t) => {
        try {
          return [t, await getStock(t)] as const;
        } catch {
          return [t, null] as const;
        }
      }),
    ).then((pairs) => {
      if (cancelled) return;
      const next: Record<string, StockDetail | null> = {};
      for (const [t, d] of pairs) next[t] = d;
      setQuotes(next);
    });
    return () => {
      cancelled = true;
    };
  }, [mounted, tickersKey]);

  if (!mounted) return null;

  async function submit() {
    const { tickers, userId } = parseShareInput(linkInput);
    if (userId != null) {
      if (!token) {
        setError("Sign in to follow another investor on the platform.");
        return;
      }
      if (userId === me?.id) {
        setError("You cannot follow your own portfolio.");
        return;
      }
      try {
        const { following } = await account.followUser(token, userId);
        setPlatformFollowing(following);
        const target = following.find((f) => f.user.id === userId);
        follow({
          label: nameInput || (target ? investorLabel(target.user) : undefined),
          tickers: [],
          userId,
          source: linkInput.trim() || undefined,
        });
        setLinkInput("");
        setNameInput("");
        setError(null);
      } catch (e) {
        setError((e as Error).message || "Could not follow that investor.");
      }
      return;
    }
    if (tickers.length === 0) {
      setError("Paste a portfolio share link (with ?u= for platform users) or tickers.");
      return;
    }
    follow({ label: nameInput, tickers, source: linkInput.trim() || undefined });
    setLinkInput("");
    setNameInput("");
    setError(null);
  }

  async function removePlatformFollow(userId: number) {
    unfollowUser(userId);
    if (token) {
      try {
        const { following } = await account.unfollowUser(token, userId);
        setPlatformFollowing(following);
      } catch {
        await loadPlatformFollowing();
      }
    }
  }

  const hasAnything =
    platformFollowing.length > 0 || localOnly.length > 0 || staleLocalPlatform.length > 0;

  return (
    <div className="space-y-8 animate-rise">
      <div>
        <h1 className="display text-4xl leading-[1.05] tracking-tight-2 md:text-5xl">
          Investors you are following
        </h1>
        <div className="hairline mt-8" />
      </div>

      <div className="card p-5">
        <div className="flex flex-col gap-3 md:flex-row md:items-end">
          <label className="flex-1">
            <input
              value={linkInput}
              onChange={(e) => {
                setLinkInput(e.target.value);
                if (error) setError(null);
              }}
              onKeyDown={(e) => e.key === "Enter" && void submit()}
              placeholder="Investor's name or profile link"
              className="w-full rounded-md border border-[var(--border)] bg-[var(--bg-elev-2)] px-3 py-2 text-sm text-white outline-none focus:border-brand-500"
            />
          </label>
          <button
            type="button"
            onClick={() => void submit()}
            className="inline-flex items-center justify-center gap-1.5 rounded-md border border-[var(--border-strong)] bg-white px-4 py-2 text-sm font-medium text-black transition-colors hover:bg-white/90"
          >
            <Plus className="h-3.5 w-3.5" />
            Follow
          </button>
        </div>
        {error && <p className="mt-2 text-xs text-red-400">{error}</p>}
        {!token && (
          <p className="mt-2 text-xs text-[var(--text-dim)]">
            <Link href="/login" className="text-brand-400 hover:underline">
              Sign in
            </Link>{" "}
            to follow investors who share their platform portfolio link (?u=).
          </p>
        )}
      </div>

      {loadingFollowing && platformFollowing.length === 0 && !hasAnything ? (
        <p className="text-sm text-[var(--text-dim)]">Loading followed portfolios…</p>
      ) : null}

      {!hasAnything && !loadingFollowing ? (
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--bg-elev)] p-16 text-center">
          <div className="eyebrow">No Investor followed yet</div>
        </div>
      ) : (
        <div className="space-y-6">
          {platformFollowing.map((entry) => (
            <PlatformFollowCard
              key={entry.user.id}
              entry={entry}
              onUnfollow={() => void removePlatformFollow(entry.user.id)}
            />
          ))}

          {staleLocalPlatform.map((f) => (
            <div key={f.id} className="card overflow-hidden opacity-80">
              <div className="card-head flex items-center justify-between gap-2">
                <span className="text-sm font-medium text-white">{f.label}</span>
                <span className="text-xs text-[var(--text-fade)]">Sign in to refresh</span>
                <button
                  onClick={() => unfollow(f.id)}
                  className="shrink-0 rounded p-1 text-[var(--text-fade)] hover:bg-[var(--bg-elev-2)] hover:text-red-400"
                  title="Remove"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}

          {localOnly.length > 0 && (
            <div className="grid gap-5 md:grid-cols-2">
              {localOnly.map((f) => (
                <TickerFollowCard
                  key={f.id}
                  label={f.label}
                  tickers={f.tickers}
                  quotes={quotes}
                  onRename={(label) => rename(f.id, label)}
                  onUnfollow={() => unfollow(f.id)}
                />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function PlatformFollowCard({
  entry,
  onUnfollow,
}: {
  entry: FollowedInvestorDto;
  onUnfollow: () => void;
}) {
  const label = investorLabel(entry.user);
  const positions = positionsFromApi(entry.positions);

  return (
    <div className="card overflow-hidden">
      <div className="card-head flex items-center justify-between gap-2">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-medium text-white">{label}</h2>
          <p className="text-xs text-[var(--text-fade)]">
            {entry.positions.length} position{entry.positions.length === 1 ? "" : "s"} · platform
          </p>
        </div>
        <button
          onClick={onUnfollow}
          className="shrink-0 rounded p-1 text-[var(--text-fade)] hover:bg-[var(--bg-elev-2)] hover:text-red-400"
          title="Unfollow"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>
      <FollowedPortfolioTable positions={positions} />
    </div>
  );
}

function TickerFollowCard({
  label,
  tickers,
  quotes,
  onRename,
  onUnfollow,
}: {
  label: string;
  tickers: string[];
  quotes: Record<string, StockDetail | null>;
  onRename: (label: string) => void;
  onUnfollow: () => void;
}) {
  return (
    <div className="card overflow-hidden">
      <div className="card-head flex items-center justify-between gap-2">
        <input
          value={label}
          onChange={(e) => onRename(e.target.value)}
          className="min-w-0 flex-1 truncate bg-transparent text-sm font-medium text-white outline-none"
          aria-label="Portfolio name"
        />
        <span className="shrink-0 text-xs text-[var(--text-fade)]">{tickers.length} tickers</span>
        <button
          onClick={onUnfollow}
          className="shrink-0 rounded p-1 text-[var(--text-fade)] hover:bg-[var(--bg-elev-2)] hover:text-red-400"
          title="Unfollow"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>
      <div className="divide-y divide-[var(--border)]">
        {tickers.map((t) => {
          const d = quotes[t];
          return (
            <div key={t} className="flex items-center justify-between px-4 py-2.5">
              <Link href={`/stock/${t}`} className="flex min-w-0 flex-col">
                <span className="font-mono text-sm font-semibold text-white">{t}</span>
                {d?.company?.name && (
                  <span className="truncate text-xs text-[var(--text-dim)]">{d.company.name}</span>
                )}
              </Link>
              <span className="tnum text-sm text-[var(--text-dim)]">
                {d?.quote?.price != null ? fmtMoney(d.quote.price) : "—"}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
