import { useState } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth-context";
import { SwipeDeck } from "@/components/SwipeDeck";

export function Home() {
  const { user, logOut } = useAuth();
  const [busy, setBusy] = useState(false);

  async function handleSignOut() {
    setBusy(true);
    try {
      await logOut();
    } catch (err) {
      console.error("Sign out failed", err);
      setBusy(false);
    }
  }

  return (
    <main className="px-4 py-4">
      <div className="mx-auto mb-4 flex w-full max-w-sm items-center justify-between gap-2 text-sm">
        <p className="truncate text-muted-foreground">{user?.email}</p>
        <div className="flex shrink-0 items-center gap-2">
          <Link
            to="/onboarding"
            className="inline-flex h-8 items-center rounded-4xl border border-border px-3 text-xs font-medium text-foreground transition-colors hover:bg-muted"
          >
            Preferences
          </Link>
          <Link
            to="/saved"
            className="inline-flex h-8 items-center rounded-4xl border border-border px-3 text-xs font-medium text-foreground transition-colors hover:bg-muted"
          >
            Saved
          </Link>
          <Button
            variant="outline"
            size="sm"
            onClick={handleSignOut}
            disabled={busy}
          >
            {busy ? "Signing out…" : "Log out"}
          </Button>
        </div>
      </div>
      <SwipeDeck />
    </main>
  );
}
