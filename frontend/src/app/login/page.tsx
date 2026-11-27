"use client";

import { FormEvent, Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { LogIn, UserPlus } from "lucide-react";
import { useAuth } from "@/lib/auth";

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginInner />
    </Suspense>
  );
}

function LoginInner() {
  const router = useRouter();
  const params = useSearchParams();
  const nextPath = params.get("next") || "/profile";

  const { token, status, error, login, signup, clearError, hydrated } = useAuth();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);

  // Recover from a prior login attempt that hung while the API was overloaded.
  useEffect(() => {
    if (status !== "loading") return;
    const id = window.setTimeout(() => {
      if (useAuth.getState().status === "loading") {
        useAuth.setState({
          status: "error",
          error:
            "Sign-in timed out. If Group screen is running, wait for it to finish or restart the backend, then try again.",
        });
      }
    }, 22_000);
    return () => window.clearTimeout(id);
  }, [status]);

  useEffect(() => {
    if (mounted && hydrated && token) router.replace(nextPath);
  }, [mounted, hydrated, token, nextPath, router]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    clearError();
    try {
      if (mode === "signup") {
        await signup(email.trim(), password, displayName.trim() || undefined);
      } else {
        await login(email.trim(), password);
      }
      router.replace(nextPath);
    } catch {
      /* error surfaced via store */
    }
  }

  if (!mounted) return null;

  return (
    <div className="mx-auto max-w-md animate-rise space-y-8">
      <div>
        <div className="eyebrow">{mode === "login" ? "Sign in" : "Create account"}</div>
        <h1 className="display mt-4 text-4xl leading-[1.05] tracking-tight-2">
          {mode === "login" ? "Welcome back." : "Join DevenIQ."}
        </h1>
        <p className="mt-4 text-[var(--text-dim)]">
          {mode === "login"
            ? "Sign in to sync your watchlist, portfolio, comparisons, and custom screens."
            : "Your watchlist, portfolio, comparisons, and custom screens are saved to your account."}
        </p>
      </div>

      <form onSubmit={submit} className="card space-y-4 p-6">
        {mode === "signup" && (
          <Field label="Display name (optional)">
            <input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Deven"
              className="field-input"
            />
          </Field>
        )}
        <Field label="Email">
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="field-input"
            autoComplete="email"
          />
        </Field>
        <Field label="Password">
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={mode === "signup" ? "At least 8 characters" : "••••••••"}
            className="field-input"
            autoComplete={mode === "signup" ? "new-password" : "current-password"}
          />
        </Field>

        {error && (
          <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={status === "loading"}
          className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-white px-4 py-3 text-sm font-medium text-black transition-colors hover:bg-white/90 disabled:opacity-60"
        >
          {mode === "login" ? <LogIn className="h-4 w-4" /> : <UserPlus className="h-4 w-4" />}
          {status === "loading"
            ? "Please wait…"
            : mode === "login"
              ? "Sign in"
              : "Create account"}
        </button>
      </form>

      <div className="text-center text-sm text-[var(--text-dim)]">
        {mode === "login" ? "No account yet?" : "Already have an account?"}{" "}
        <button
          type="button"
          onClick={() => {
            clearError();
            setMode(mode === "login" ? "signup" : "login");
          }}
          className="font-medium text-white underline-offset-4 hover:underline"
        >
          {mode === "login" ? "Create one" : "Sign in"}
        </button>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mono mb-2 block text-[10px] uppercase tracking-[0.16em] text-[var(--text-fade)]">
        {label}
      </span>
      {children}
    </label>
  );
}
