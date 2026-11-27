"use client";

import Link from "next/link";
import { LogIn, UserRound } from "lucide-react";
import { useAuth } from "@/lib/auth";

export function OverviewAuthButton() {
  const { token, user, hydrated } = useAuth();
  const signedIn = hydrated && !!token && !!user;

  if (signedIn) {
    return (
      <Link
        href="/profile"
        className="group inline-flex items-center gap-2 rounded-full border border-white/20 px-5 py-3 text-sm font-medium text-white/90 transition duration-300 ease-smooth hover:border-white/40 hover:text-white"
      >
        <UserRound className="h-4 w-4" />
        {user!.display_name || user!.email.split("@")[0]}
      </Link>
    );
  }

  return (
    <Link
      href="/login"
      className="group inline-flex items-center gap-2 rounded-full border border-white/20 px-5 py-3 text-sm font-medium text-white/90 transition duration-300 ease-smooth hover:border-white/40 hover:text-white"
    >
      <LogIn className="h-4 w-4" />
      Log in
    </Link>
  );
}
