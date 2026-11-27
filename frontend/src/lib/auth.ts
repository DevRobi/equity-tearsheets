"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import {
  fetchMe,
  login as apiLogin,
  signup as apiSignup,
  updateMe as apiUpdateMe,
  type AuthUser,
} from "./api";
import { DEMO_DISABLED_MSG, DEMO_TOKEN, DEMO_USER, IS_DEMO } from "./demo";

type AuthState = {
  token: string | null;
  user: AuthUser | null;
  status: "idle" | "loading" | "authenticated" | "error";
  error: string | null;
  hydrated: boolean;
  signup: (email: string, password: string, displayName?: string) => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
  updateProfile: (payload: { display_name?: string | null; bio?: string | null }) => Promise<void>;
  clearError: () => void;
};

export const useAuth = create<AuthState>()(
  persist(
    (set, get) => ({
      // Demo mode: a fake signed-in visitor so the login-gated nav shows every page.
      token: IS_DEMO ? DEMO_TOKEN : null,
      user: IS_DEMO ? DEMO_USER : null,
      status: IS_DEMO ? "authenticated" : "idle",
      error: null,
      hydrated: IS_DEMO,

      async signup(email, password, displayName) {
        if (IS_DEMO) throw new Error(DEMO_DISABLED_MSG);
        set({ status: "loading", error: null });
        try {
          const { token, user } = await apiSignup(email, password, displayName);
          set({ token, user, status: "authenticated", error: null });
        } catch (e) {
          set({ status: "error", error: (e as Error).message });
          throw e;
        }
      },

      async login(email, password) {
        if (IS_DEMO) throw new Error(DEMO_DISABLED_MSG);
        set({ status: "loading", error: null });
        try {
          const { token, user } = await apiLogin(email, password);
          set({ token, user, status: "authenticated", error: null, hydrated: true });
        } catch (e) {
          set({ status: "error", error: (e as Error).message });
          throw e;
        }
      },

      logout() {
        if (IS_DEMO) return;
        set({ token: null, user: null, status: "idle", error: null });
      },

      async refresh() {
        if (IS_DEMO) return;
        const token = get().token;
        if (!token) return;
        try {
          const { user } = await fetchMe(token);
          set({ user, status: "authenticated" });
        } catch {
          // Token expired or invalid — drop it.
          set({ token: null, user: null, status: "idle" });
        }
      },

      async updateProfile(payload) {
        if (IS_DEMO) throw new Error(DEMO_DISABLED_MSG);
        const token = get().token;
        if (!token) throw new Error("Not signed in");
        const { user } = await apiUpdateMe(token, payload);
        set({ user });
      },

      clearError() {
        set({ error: null });
      },
    }),
    {
      name: IS_DEMO ? "deveniq-demo-auth" : "valueline-auth",
      partialize: (s) => (IS_DEMO ? {} : { token: s.token, user: s.user }),
      onRehydrateStorage: () => (state) => {
        const markHydrated = () => useAuth.setState({ hydrated: true });
        if (!state?.token) {
          markHydrated();
          return;
        }
        // Never block the UI if /api/auth/me is slow (e.g. API busy with Group screen).
        const fallback = window.setTimeout(markHydrated, 5_000);
        void state.refresh().finally(() => {
          window.clearTimeout(fallback);
          markHydrated();
        });
      },
    },
  ),
);
