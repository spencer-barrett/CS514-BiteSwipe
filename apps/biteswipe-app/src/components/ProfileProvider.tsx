import { useCallback, useEffect, useState, type ReactNode } from "react";
import type { User } from "firebase/auth";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { ProfileContext, type ProfileValue } from "@/lib/profile-context";
import type { UserProfile } from "@/lib/types";

type FetchState = {
  user: User | null;
  profile: UserProfile | null;
  error: string | null;
};

export function ProfileProvider({ children }: { children: ReactNode }) {
  const { user, loading: authLoading } = useAuth();
  const [reloadKey, setReloadKey] = useState(0);
  const [state, setState] = useState<FetchState>({
    user: null,
    profile: null,
    error: null,
  });

  useEffect(() => {
    if (!user) return;
    let cancelled = false;

    apiFetch("/api/me")
      .then(async (res) => {
        if (!res.ok) throw new Error(`Could not load profile (${res.status})`);
        return (await res.json()) as UserProfile;
      })
      .then((profile) => {
        if (!cancelled) {
          setState({ user, profile, error: null });
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setState({
            user,
            profile: null,
            error:
              err instanceof Error ? err.message : "Could not load profile",
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [user, reloadKey]);

  const retry = useCallback(() => {
    setState({ user: null, profile: null, error: null });
    setReloadKey((k) => k + 1);
  }, []);

  const setProfile = useCallback(
    (profile: UserProfile) => {
      if (!user) return;
      setState({ user, profile, error: null });
    },
    [user],
  );

  const isCurrentUserState = user !== null && state.user === user;
  const value: ProfileValue = {
    profile: isCurrentUserState ? state.profile : null,
    loading: authLoading || (user !== null && !isCurrentUserState),
    error: isCurrentUserState ? state.error : null,
    retry,
    setProfile,
  };

  return <ProfileContext value={value}>{children}</ProfileContext>;
}
