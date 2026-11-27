"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { LogIn, LogOut } from "lucide-react";
import { ScreenerJobsIndicator } from "./ScreenerJobsIndicator";
import { cn } from "@/lib/cn";
import { useAuth } from "@/lib/auth";

export function TopNav() {
  const pathname = usePathname();
  const [scrolled, setScrolled] = useState(false);
  const { user, token, logout, hydrated } = useAuth();
  const loggedIn = hydrated && !!token && !!user;

  const links = loggedIn
    ? [
        { href: "/search", label: "Search" },
        { href: "/portfolio", label: "Portfolio" },
        { href: "/watchlist", label: "Watchlist" },
        { href: "/screener", label: "Screener" },
        { href: "/superinvestors", label: "Superinvestors" },
        { href: "/best-ideas", label: "Best ideas" },
        { href: "/compare", label: "Compare" },
        { href: "/alerts", label: "Alerts" },
        { href: "/following", label: "Following" },
        { href: "/profile", label: "Profile" },
      ]
    : [{ href: "/", label: "Overview" }];

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header
      className={cn(
        "sticky top-0 z-40 transition-all duration-500 ease-smooth",
        scrolled
          ? "border-b border-[var(--border)] bg-black/75 backdrop-blur-xl"
          : "border-b border-transparent bg-transparent",
      )}
    >
      <div className="mx-auto flex max-w-[1400px] items-center gap-8 px-6 py-4">
        <Link href="/" className="group flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-md border border-white/20 bg-gradient-to-r from-[var(--accent)] to-[var(--accent-green)] text-[9px] font-bold tracking-normal text-black">
            DIQ
          </span>
          <span className="text-[13px] font-medium tracking-tight text-white">
            DevenIQ
          </span>
        </Link>

        <nav className="flex items-center gap-0.5">
          {links.map((l) => {
            const active =
              l.href === "/"
                  ? pathname === "/"
                  : pathname?.startsWith(l.href);
            return (
              <Link
                key={l.label}
                href={l.href}
                className={cn(
                  "relative whitespace-nowrap rounded-md px-3 py-1.5 text-[13px] transition-colors duration-300 ease-smooth",
                  active
                    ? "text-white"
                    : "text-[var(--text-fade)] hover:text-white",
                )}
              >
                {l.label}
                {active && (
                  <span className="pointer-events-none absolute inset-x-3 -bottom-[1px] h-[1px] bg-gradient-to-r from-[var(--accent)] to-[var(--accent-green)] opacity-90" />
                )}
              </Link>
            );
          })}
        </nav>

        <div className="flex-1" />

        <ScreenerJobsIndicator />

        {hydrated && token && user ? (
          <div className="flex items-center gap-1">
            <Link
              href="/profile"
              className="max-w-[9rem] truncate rounded-full border border-[var(--border)] px-2.5 py-1 text-[12px] text-[var(--text-dim)] transition-colors hover:border-[var(--border-strong)] hover:text-white"
              title={user.email}
            >
              {user.display_name || user.email.split("@")[0]}
            </Link>
            <button
              onClick={() => logout()}
              className="rounded-full p-1.5 text-[var(--text-fade)] transition-colors hover:text-white"
              aria-label="Sign out"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        ) : (
          <Link
            href="/login"
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-strong)] bg-[var(--bg-elev)] px-3 py-1 text-[12px] font-medium text-white transition-colors hover:border-blue-400/60 hover:bg-blue-500/10 hover:text-blue-100"
          >
            <LogIn className="h-3 w-3" />
            Login
          </Link>
        )}
      </div>
    </header>
  );
}
