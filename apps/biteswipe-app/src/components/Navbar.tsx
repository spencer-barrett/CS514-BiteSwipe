import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router";
import { Menu } from "@base-ui/react/menu";
import {
  RiArrowDownSLine,
  RiEqualizerFill,
  RiEqualizerLine,
  RiHeart3Fill,
  RiHeart3Line,
  RiLogoutBoxRLine,
  RiStackFill,
  RiStackLine,
  RiUser3Line,
  type RemixiconComponentType,
} from "@remixicon/react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/lib/auth-context";

type NavItem = {
  to: string;
  label: string;
  icon: RemixiconComponentType;
  activeIcon: RemixiconComponentType;
  end?: boolean;
};

const navItems: NavItem[] = [
  {
    to: "/",
    label: "Discover",
    icon: RiStackLine,
    activeIcon: RiStackFill,
    end: true,
  },
  {
    to: "/saved",
    label: "Saved",
    icon: RiHeart3Line,
    activeIcon: RiHeart3Fill,
  },
  {
    to: "/onboarding",
    label: "Preferences",
    icon: RiEqualizerLine,
    activeIcon: RiEqualizerFill,
  },
];

function Wordmark() {
  return (
    <Link
      to="/"
      aria-label="BiteSwipe home"
      className="text-xl font-black tracking-tight"
    >
      <span className="text-brand">Bite</span>
      <span className="text-foreground">Swipe</span>
    </Link>
  );
}

function AccountMenu() {
  const { user, logOut } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);

  const email = user?.email ?? "";
  const initial = (email[0] ?? "?").toUpperCase();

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
    <Menu.Root>
      <Menu.Trigger
        aria-label="Account menu"
        className="flex h-10 cursor-pointer items-center gap-2 rounded-full border border-border bg-background pr-2 pl-1 text-muted-foreground transition-colors outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/30 aria-expanded:bg-muted"
      >
        <span className="flex size-8 items-center justify-center rounded-full bg-foreground text-sm font-semibold text-background">
          {initial}
        </span>
        <span className="hidden max-w-40 truncate text-sm font-medium text-foreground lg:inline">
          {email}
        </span>
        <RiArrowDownSLine className="size-4" aria-hidden />
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner sideOffset={8} align="end" className="z-50">
          <Menu.Popup className="w-60 origin-(--transform-origin) rounded-xl border border-border bg-popover p-1.5 text-popover-foreground shadow-lg outline-none">
            <div className="border-b border-border px-3 pt-2 pb-3">
              <p className="text-xs text-muted-foreground">Signed in as</p>
              <p className="truncate text-sm font-semibold">{email}</p>
            </div>
            <Menu.Item
              onClick={() => void navigate("/onboarding")}
              className="mt-1.5 flex h-10 cursor-pointer items-center gap-2.5 rounded-lg px-3 text-sm outline-none select-none data-highlighted:bg-muted"
            >
              <RiUser3Line className="size-4" aria-hidden />
              Food preferences
            </Menu.Item>
            <Menu.Item
              disabled={busy}
              closeOnClick={false}
              onClick={() => void handleSignOut()}
              className="flex h-10 cursor-pointer items-center gap-2.5 rounded-lg px-3 text-sm text-brand outline-none select-none data-disabled:opacity-50 data-highlighted:bg-muted"
            >
              <RiLogoutBoxRLine className="size-4" aria-hidden />
              {busy ? "Signing out…" : "Log out"}
            </Menu.Item>
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  );
}

/** Top bar: wordmark, desktop tabs (md+), and the account menu. */
export function Navbar() {
  return (
    <header className="sticky top-0 z-40 border-b border-border bg-background/95 backdrop-blur">
      <div className="mx-auto flex h-16 w-full max-w-5xl items-center gap-4 px-4">
        <div className="flex flex-1 items-center">
          <Wordmark />
        </div>

        <nav aria-label="Main" className="hidden h-full items-stretch md:flex">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                cn(
                  "relative flex items-center gap-2 px-4 text-sm font-semibold transition-colors hover:bg-muted",
                  isActive
                    ? "text-foreground after:absolute after:inset-x-3 after:-bottom-px after:h-0.75 after:rounded-t-full after:bg-brand"
                    : "text-muted-foreground hover:text-foreground",
                )
              }
            >
              {({ isActive }) => {
                const Icon = isActive ? item.activeIcon : item.icon;
                return (
                  <>
                    <Icon className="size-5" aria-hidden />
                    {item.label}
                  </>
                );
              }}
            </NavLink>
          ))}
        </nav>

        <div className="flex flex-1 justify-end">
          <AccountMenu />
        </div>
      </div>
    </header>
  );
}

/** Bottom tab bar for phones (hidden at md+). */
export function MobileTabBar() {
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-3 border-t border-border bg-background pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      {navItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          className={({ isActive }) =>
            cn(
              "flex h-16 flex-col items-center justify-center gap-1 text-xs font-semibold transition-colors",
              isActive ? "text-brand" : "text-muted-foreground",
            )
          }
        >
          {({ isActive }) => {
            const Icon = isActive ? item.activeIcon : item.icon;
            return (
              <>
                <Icon className="size-6" aria-hidden />
                {item.label}
              </>
            );
          }}
        </NavLink>
      ))}
    </nav>
  );
}
