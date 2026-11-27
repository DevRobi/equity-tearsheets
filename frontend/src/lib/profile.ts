"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

export type UserProfile = {
  username: string;
  email: string;
  notificationEmail: string;
  emailNotifications: boolean;
};

type State = {
  profile: UserProfile;
  updateProfile: (patch: Partial<UserProfile>) => void;
};

const DEFAULT_PROFILE: UserProfile = {
  username: "",
  email: "",
  notificationEmail: "",
  emailNotifications: false,
};

export const useProfile = create<State>()(
  persist(
    (set) => ({
      profile: DEFAULT_PROFILE,
      updateProfile: (patch) => {
        set((state) => {
          const next = { ...state.profile, ...patch };
          if (
            patch.email !== undefined &&
            state.profile.notificationEmail.trim() === "" &&
            patch.email.trim() !== ""
          ) {
            next.notificationEmail = patch.email;
          }
          return { profile: next };
        });
      },
    }),
    { name: "valueline:profile" },
  ),
);
