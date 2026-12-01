import { useLocation, useNavigate, useParams } from "react-router";
import { RiArrowLeftLine } from "@remixicon/react";
import { RestaurantDetailContent } from "@/components/RestaurantDetailContent";
import type { Restaurant } from "@/lib/types";

type LocationState = {
  restaurant?: Restaurant;
} | null;

export function RestaurantDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as LocationState;

  const parsedId = Number(id);
  const validId = Number.isInteger(parsedId) && parsedId > 0;

  function handleBack() {
    const historyState = window.history.state as { idx?: unknown } | null;
    const hasInAppHistory =
      typeof historyState?.idx === "number" && historyState.idx > 0;
    void (hasInAppHistory ? navigate(-1) : navigate("/"));
  }

  return (
    <main className="mx-auto w-full max-w-2xl px-4 py-6">
      <button
        type="button"
        onClick={handleBack}
        className="mb-4 inline-flex cursor-pointer items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-foreground"
      >
        <RiArrowLeftLine className="size-4" aria-hidden />
        <span>Back</span>
      </button>

      {validId ? (
        <div className="rounded-2xl border border-border bg-card p-5 shadow-xs sm:p-6">
          <RestaurantDetailContent
            key={parsedId}
            restaurantId={parsedId}
            initialSummary={state?.restaurant}
          />
        </div>
      ) : (
        <div className="rounded-2xl border border-border bg-card py-12 text-center">
          <p className="text-base font-medium text-foreground">
            Invalid restaurant ID.
          </p>
        </div>
      )}
    </main>
  );
}
