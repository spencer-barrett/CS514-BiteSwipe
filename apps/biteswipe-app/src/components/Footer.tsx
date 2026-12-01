import { RiArrowRightUpLine } from "@remixicon/react";

const MARKETING_URL = "https://cs514-biteswipe.pages.dev";

const linkClass =
  "px-3 py-2.5 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground";

/** Site footer linking back to the BiteSwipe marketing site. */
export function Footer() {
  return (
    <footer className="border-t border-border bg-background">
      <div className="mx-auto flex w-full max-w-5xl flex-col items-center gap-2 px-4 py-5 md:flex-row md:justify-between md:gap-4">
        <div className="order-last flex items-center gap-3 md:order-first">
          <a
            href={`${MARKETING_URL}/`}
            aria-label="BiteSwipe website"
            className="hidden text-lg font-black tracking-tight md:inline"
          >
            <span className="text-brand">Bite</span>
            <span className="text-foreground">Swipe</span>
          </a>
          <p className="text-xs text-muted-foreground md:text-sm">
            © {new Date().getFullYear()} BiteSwipe
          </p>
        </div>

        <nav
          aria-label="BiteSwipe website"
          className="flex flex-wrap items-center justify-center gap-1"
        >
          <a href={`${MARKETING_URL}/about`} className={linkClass}>
            About
          </a>
          <a href={`${MARKETING_URL}/blog`} className={linkClass}>
            Blog
          </a>
          <a
            href={`${MARKETING_URL}/`}
            className="inline-flex items-center gap-1.5 px-3 py-2.5 text-sm font-semibold text-foreground transition-colors hover:bg-muted md:ml-2 md:h-9 md:rounded-full md:border md:border-border md:px-3.5 md:py-0"
          >
            <span className="md:hidden">Website</span>
            <span className="hidden md:inline">Visit website</span>
            <RiArrowRightUpLine className="size-4" aria-hidden />
          </a>
        </nav>
      </div>
    </footer>
  );
}
