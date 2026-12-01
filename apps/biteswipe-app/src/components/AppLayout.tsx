import { Outlet } from "react-router";
import { MobileTabBar, Navbar } from "@/components/Navbar";
import { useProfile } from "@/lib/profile-context";

/**
 * Shell for signed-in pages. Navigation is hidden during first-time
 * onboarding, since ProtectedRoute would bounce every tab back there anyway.
 */
export function AppLayout() {
  const { profile } = useProfile();
  const showNav = profile?.onboarding_completed ?? false;

  if (!showNav) return <Outlet />;

  return (
    <div className="flex min-h-dvh flex-col">
      <Navbar />
      <div className="flex flex-1 flex-col pb-[calc(4rem+env(safe-area-inset-bottom))] md:pb-0">
        <Outlet />
      </div>
      <MobileTabBar />
    </div>
  );
}
