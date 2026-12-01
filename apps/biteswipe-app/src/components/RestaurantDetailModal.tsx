import { useEffect } from "react";
import { Link } from "react-router";
import { RiCloseLine, RiExternalLinkLine } from "@remixicon/react";
import { RestaurantDetailContent } from "./RestaurantDetailContent";
import type { Restaurant } from "@/lib/types";

type RestaurantDetailModalProps = {
  restaurant: Restaurant | null;
  onClose: () => void;
};

export function RestaurantDetailModal({
  restaurant,
  onClose,
}: RestaurantDetailModalProps) {
  useEffect(() => {
    if (!restaurant) return;

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKeyDown);

    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [restaurant, onClose]);

  if (!restaurant) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`${restaurant.name} details`}
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-0 backdrop-blur-xs sm:items-center sm:p-4"
      onClick={onClose}
    >
      <div
        className="relative max-h-[90dvh] w-full max-w-lg overflow-y-auto rounded-t-2xl border border-border bg-background p-5 shadow-2xl sm:rounded-2xl sm:p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between gap-2">
          <Link
            to={`/restaurants/${restaurant.id}`}
            state={{ restaurant }}
            className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <span>Open full page</span>
            <RiExternalLinkLine className="size-3.5" aria-hidden />
          </Link>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close details"
            className="flex size-8 cursor-pointer items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            <RiCloseLine className="size-5" aria-hidden />
          </button>
        </div>

        <RestaurantDetailContent
          key={restaurant.id}
          restaurantId={restaurant.id}
          initialSummary={restaurant}
        />
      </div>
    </div>
  );
}
