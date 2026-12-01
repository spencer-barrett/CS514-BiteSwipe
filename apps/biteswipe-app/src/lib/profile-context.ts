import { createContext, use } from "react";
import type { UserProfile } from "./types";

export type ProfileValue = {
  profile: UserProfile | null;
  loading: boolean;
  error: string | null;
  retry: () => void;
  setProfile: (profile: UserProfile) => void;
};

export const ProfileContext = createContext<ProfileValue | null>(null);

export function useProfile(): ProfileValue {
  const ctx = use(ProfileContext);
  if (!ctx) throw new Error("useProfile must be used inside ProfileProvider");
  return ctx;
}
