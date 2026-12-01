import { Outlet, useLocation } from "react-router";
import { Footer } from "@/components/Footer";
import { MobileTabBar, Navbar } from "@/components/Navbar";
import { useProfile } from "@/lib/profile-context";

/**
 * Shell for signed-in pages. Navigation is hidden during first-time
 * onboarding, since ProtectedRoute would bounce every tab back there anyway.
 * The footer is left off Discover so the swipe deck keeps the full screen.
 */
export function AppLayout() {
  const { profile } = useProfile();
  const { pathname } = useLocation();
  const showNav = profile?.onboarding_completed ?? false;
  const showFooter = pathname !== "/";

  if (!showNav) return <Outlet />;

  return (
    <div className="flex min-h-dvh flex-col">
      <Navbar />
      <div className="flex flex-1 flex-col pb-[calc(4rem+env(safe-area-inset-bottom))] md:pb-0">
        <div className="flex flex-1 flex-col">
          <Outlet />
        </div>
        {showFooter && <Footer />}
      </div>
      <MobileTabBar />
    </div>
  );
}
