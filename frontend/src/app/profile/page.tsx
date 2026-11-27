"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Bell, LogIn, Mail, Save, UserRound } from "lucide-react";
import { useProfile } from "@/lib/profile";
import { useAuth } from "@/lib/auth";

export default function ProfilePage() {
  const profile = useProfile((state) => state.profile);
  const updateProfile = useProfile((state) => state.updateProfile);
  const { user, token, hydrated, updateProfile: updateAccount } = useAuth();
  const [mounted, setMounted] = useState(false);
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [bio, setBio] = useState("");
  const [notificationEmail, setNotificationEmail] = useState("");
  const [emailNotifications, setEmailNotifications] = useState(false);
  const [savedAt, setSavedAt] = useState<number | null>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted) return;
    setUsername(user?.display_name || profile.username);
    setEmail(user?.email || profile.email);
    setBio(user?.bio || "");
    setNotificationEmail(profile.notificationEmail || user?.email || profile.email);
    setEmailNotifications(profile.emailNotifications);
  }, [mounted, profile, user]);

  const effectiveNotificationEmail = useMemo(
    () => notificationEmail.trim() || email.trim(),
    [email, notificationEmail],
  );

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    updateProfile({
      username: username.trim(),
      email: email.trim(),
      notificationEmail: effectiveNotificationEmail,
      emailNotifications,
    });
    if (token) {
      try {
        await updateAccount({ display_name: username.trim() || null, bio: bio.trim() || null });
      } catch {
        /* ignore network errors; local prefs still saved */
      }
    }
    setSavedAt(Date.now());
  }

  if (!mounted) return null;

  const signedIn = hydrated && !!token && !!user;

  return (
    <div className="space-y-8 animate-rise">
      <div>
        <h1 className="display text-4xl leading-[1.05] tracking-tight-2 md:text-5xl">
          {signedIn ? "Your account" : "Account"}
        </h1>
        {!signedIn && (
          <p className="mt-5 max-w-2xl text-[var(--text-dim)]">
            Sign in to save your profile, watchlist, portfolio, comparisons, and custom screens to your account.
          </p>
        )}
        <div className="hairline mt-8" />
      </div>

      {!signedIn && (
        <Link
          href="/login?next=/profile"
          className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2.5 text-sm font-medium text-black transition-colors hover:bg-white/90"
        >
          <LogIn className="h-4 w-4" /> Sign in or create an account
        </Link>
      )}

      <form onSubmit={save} className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section className="card overflow-hidden">
          <div className="card-head">
            <UserRound className="h-3.5 w-3.5" />
            {signedIn ? "Account" : "Account (local)"}
          </div>
          <div className="grid gap-4 p-5 md:grid-cols-2">
            <Field label={signedIn ? "Display name" : "Username"}>
              <input
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                placeholder="yourname"
                className="field-input"
              />
            </Field>
            <Field label="Email">
              <input
                type="email"
                value={email}
                readOnly={signedIn}
                onChange={(event) => {
                  if (signedIn) return;
                  setEmail(event.target.value);
                  if (!notificationEmail.trim()) setNotificationEmail(event.target.value);
                }}
                placeholder="you@example.com"
                className="field-input"
              />
            </Field>
            <div className="md:col-span-2">
              <Field label="Bio">
                <textarea
                  value={bio}
                  onChange={(event) => setBio(event.target.value)}
                  placeholder={signedIn ? "A short note about your investing focus…" : "Sign in to save a bio"}
                  rows={3}
                  disabled={!signedIn}
                  className="field-input resize-y disabled:opacity-60"
                />
              </Field>
            </div>
            <Field label="Notification email">
              <input
                type="email"
                value={notificationEmail}
                onChange={(event) => setNotificationEmail(event.target.value)}
                placeholder={email || "alerts@example.com"}
                className="field-input"
              />
            </Field>
            <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] p-4">
              <div className="mono text-[10px] uppercase tracking-[0.16em] text-[var(--text-fade)]">
                Effective destination
              </div>
              <div className="mt-3 flex items-center gap-2 text-sm text-white">
                <Mail className="h-4 w-4 text-[var(--text-dim)]" />
                <span>{effectiveNotificationEmail || "No email set"}</span>
              </div>
            </div>
          </div>
        </section>

        <aside className="space-y-5">
          <section className="card overflow-hidden">
            <div className="card-head">
              <Bell className="h-3.5 w-3.5" />
              Notifications
            </div>
            <div className="space-y-4 p-5">
              <label className="flex cursor-pointer items-center justify-between gap-4 rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] p-4">
                <span>
                  <span className="block text-sm font-medium text-white">Email alerts</span>
                </span>
                <input
                  type="checkbox"
                  checked={emailNotifications}
                  onChange={(event) => setEmailNotifications(event.target.checked)}
                  className="h-4 w-4 accent-white"
                />
              </label>
            </div>
          </section>

          <button
            type="submit"
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-white px-4 py-3 text-sm font-medium text-black transition-colors duration-300 ease-smooth hover:bg-white/90"
          >
            <Save className="h-4 w-4" />
            Save profile
          </button>
          {savedAt ? (
            <div className="mono text-center text-[10px] uppercase tracking-[0.16em] text-emerald-300">
              Saved {new Date(savedAt).toLocaleTimeString()}
            </div>
          ) : null}
        </aside>
      </form>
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
