import { Navigate, Outlet, useLocation } from "react-router";
import { RiRefreshLine } from "@remixicon/react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth-context";
import { useProfile } from "@/lib/profile-context";

export function ProtectedRoute() {
  const { user, loading: authLoading, logOut } = useAuth();
  const {
    profile,
    loading: profileLoading,
    error: profileError,
    retry,
  } = useProfile();
  const location = useLocation();

  if (authLoading) return null;
  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (profileLoading) {
    return (
      <main className="flex min-h-dvh items-center justify-center px-4">
        <p className="text-sm text-muted-foreground">Loading your account…</p>
      </main>
    );
  }

  if (profileError || !profile) {
    return (
      <main className="flex min-h-dvh flex-col items-center justify-center gap-3 px-4 text-center">
        <p className="text-lg font-semibold text-foreground">
          Couldn't load your account
        </p>
        <p className="max-w-sm text-sm text-muted-foreground">
          {profileError ?? "Please try again."}
        </p>
        <div className="mt-2 flex items-center gap-2">
          <Button onClick={retry}>
            <RiRefreshLine className="size-4" aria-hidden />
            Try again
          </Button>
          <Button variant="outline" onClick={() => void logOut()}>
            Log out
          </Button>
        </div>
      </main>
    );
  }

  if (!profile.onboarding_completed && location.pathname !== "/onboarding") {
    return <Navigate to="/onboarding" state={{ from: location }} replace />;
  }

  return <Outlet />;
}