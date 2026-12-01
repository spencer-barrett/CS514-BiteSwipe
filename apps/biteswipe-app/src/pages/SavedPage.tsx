import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import {
  RiArrowLeftLine,
  RiCloseLine,
  RiHeartFill,
  RiRefreshLine,
  RiStarFill,
} from "@remixicon/react";
import { Button } from "@/components/ui/button";
import { RestaurantDetailModal } from "@/components/RestaurantDetailModal";
import { apiFetch } from "@/lib/api";
import type { Restaurant, SwipedRestaurant } from "@/lib/types";

type Tab = "liked" | "passed";

const PAGE_SIZE = 50;

export function SavedPage() {
  const [tab, setTab] = useState<Tab>("liked");
  const [items, setItems] = useState<SwipedRestaurant[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [togglingIds, setTogglingIds] = useState<Set<number>>(new Set());
  const [detailTarget, setDetailTarget] = useState<Restaurant | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  // Incremented on every tab change or full reload so stale Load More responses
  // from a previous tab can never overwrite the current tab's list.
  const requestEpochRef = useRef(0);
  const itemsRef = useRef<SwipedRestaurant[]>([]);

  function setItemsBoth(next: SwipedRestaurant[]) {
    itemsRef.current = next;
    setItems(next);
  }

  useEffect(() => {
    let cancelled = false;
    const epoch = ++requestEpochRef.current;
    const likedParam = tab === "liked" ? "true" : "false";

    apiFetch(`/api/swipes?liked=${likedParam}&limit=${PAGE_SIZE}&offset=0`)
      .then(async (res) => {
        if (!res.ok) throw new Error(`Could not load swipes (${res.status})`);
        return (await res.json()) as SwipedRestaurant[];
      })
      .then((data) => {
        if (!cancelled && epoch === requestEpochRef.current) {
          setItemsBoth(data);
          setHasMore(data.length === PAGE_SIZE);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled && epoch === requestEpochRef.current) {
          setError(
            err instanceof Error ? err.message : "Could not load swipes",
          );
        }
      })
      .finally(() => {
        if (!cancelled && epoch === requestEpochRef.current) {
          setLoading(false);
          setLoadingMore(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [tab, reloadKey]);

  function selectTab(nextTab: Tab) {
    if (nextTab === tab) return;
    setTab(nextTab);
    setItemsBoth([]);
    setHasMore(false);
    setLoading(true);
    setLoadingMore(false);
    setError(null);
  }

  function handleRetry() {
    setLoading(true);
    setLoadingMore(false);
    setError(null);
    setReloadKey((k) => k + 1);
  }

  async function handleLoadMore() {
    if (loadingMore || !hasMore || togglingIds.size > 0) return;
    const epoch = requestEpochRef.current;
    const likedParam = tab === "liked" ? "true" : "false";
    const offset = itemsRef.current.length;

    setLoadingMore(true);
    setError(null);
    try {
      const res = await apiFetch(
        `/api/swipes?liked=${likedParam}&limit=${PAGE_SIZE}&offset=${offset}`,
      );
      if (!res.ok) throw new Error(`Could not load more swipes (${res.status})`);
      const batch: SwipedRestaurant[] = await res.json();
      if (epoch !== requestEpochRef.current) return;

      const existing = new Set(itemsRef.current.map((item) => item.id));
      const fresh = batch.filter((item) => !existing.has(item.id));
      setItemsBoth([...itemsRef.current, ...fresh]);
      setHasMore(batch.length === PAGE_SIZE);
    } catch (err) {
      if (epoch === requestEpochRef.current) {
        setError(
          err instanceof Error ? err.message : "Could not load more swipes",
        );
      }
    } finally {
      if (epoch === requestEpochRef.current) {
        setLoadingMore(false);
      }
    }
  }

  async function handleFlipSwipe(restaurant: SwipedRestaurant) {
    if (loadingMore) return;
    const epoch = requestEpochRef.current;
    const nextLiked = !restaurant.liked;
    setTogglingIds((prev) => new Set(prev).add(restaurant.id));
    setError(null);

    try {
      const res = await apiFetch("/api/swipes", {
        method: "POST",
        body: JSON.stringify({ restaurant_id: restaurant.id, liked: nextLiked }),
      });
      if (!res.ok) throw new Error(`Could not update swipe (${res.status})`);
      if (epoch !== requestEpochRef.current) return;

      const next = itemsRef.current.filter((item) => item.id !== restaurant.id);
      setItemsBoth(next);
      if (next.length === 0 && hasMore) {
        setLoading(true);
        setReloadKey((k) => k + 1);
      }
    } catch (err) {
      if (epoch === requestEpochRef.current) {
        setError(
          err instanceof Error ? err.message : "Could not update restaurant",
        );
      }
    } finally {
      setTogglingIds((prev) => {
        const next = new Set(prev);
        next.delete(restaurant.id);
        return next;
      });
    }
  }

  return (
    <main className="mx-auto w-full max-w-4xl px-4 py-6">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-foreground"
          >
            <RiArrowLeftLine className="size-4" aria-hidden />
            <span>Back to Discover</span>
          </Link>
        </div>

        <div
          role="tablist"
          aria-label="Swipe history filter"
          className="inline-flex rounded-full bg-muted p-1"
        >
          <button
            type="button"
            role="tab"
            aria-selected={tab === "liked"}
            onClick={() => selectTab("liked")}
            className={
              tab === "liked"
                ? "cursor-pointer rounded-full bg-background px-4 py-1.5 text-sm font-semibold text-foreground shadow-xs"
                : "cursor-pointer rounded-full px-4 py-1.5 text-sm font-medium text-muted-foreground hover:text-foreground"
            }
          >
            Liked
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "passed"}
            onClick={() => selectTab("passed")}
            className={
              tab === "passed"
                ? "cursor-pointer rounded-full bg-background px-4 py-1.5 text-sm font-semibold text-foreground shadow-xs"
                : "cursor-pointer rounded-full px-4 py-1.5 text-sm font-medium text-muted-foreground hover:text-foreground"
            }
          >
            Passed
          </button>
        </div>
      </div>

      <h1 className="mb-4 text-2xl font-black tracking-tight text-foreground">
        {tab === "liked" ? "Saved Restaurants" : "Passed Restaurants"}
      </h1>

      {error && (
        <div
          role="alert"
          className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          <span>{error}</span>
          <Button variant="outline" size="sm" onClick={handleRetry}>
            <RiRefreshLine className="size-3.5" aria-hidden />
            Retry
          </Button>
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div
              key={idx}
              className="h-64 animate-pulse rounded-2xl bg-muted"
            />
          ))}
        </div>
      ) : items.length === 0 && !hasMore ? (
        <div className="flex flex-col items-center gap-3 rounded-2xl border border-border bg-card py-16 text-center">
          <p className="text-lg font-semibold text-foreground">
            {tab === "liked"
              ? "No saved restaurants yet"
              : "No passed restaurants yet"}
          </p>
          <p className="text-sm text-muted-foreground">
            {tab === "liked"
              ? "Swipe right on restaurants you want to try and they'll appear here."
              : "Restaurants you pass on will appear here in case you change your mind."}
          </p>
          <Link
            to="/"
            className="mt-2 inline-flex h-9 items-center justify-center rounded-4xl bg-brand px-5 text-sm font-medium text-brand-foreground transition-colors hover:bg-brand/90"
          >
            Start swiping
          </Link>
        </div>
      ) : (
        <>
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((restaurant) => {
              const photo = restaurant.photo_urls[0];
              const isToggling = togglingIds.has(restaurant.id);
              return (
                <li
                  key={restaurant.id}
                  className="flex flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-xs transition-shadow hover:shadow-md"
                >
                  <button
                    type="button"
                    onClick={() => setDetailTarget(restaurant)}
                    className="group relative aspect-16/10 w-full cursor-pointer overflow-hidden bg-muted text-left"
                  >
                    {photo ? (
                      <img
                        src={photo}
                        alt={restaurant.name}
                        className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
                        loading="lazy"
                      />
                    ) : (
                      <div className="flex h-full w-full items-center justify-center bg-brand/10 p-4">
                        <span className="text-center text-xl font-black text-brand/40">
                          {restaurant.name}
                        </span>
                      </div>
                    )}

                    {restaurant.external_rating !== null && (
                      <div className="absolute top-2.5 right-2.5 flex items-center gap-1 rounded-full bg-black/65 px-2.5 py-0.5 text-xs font-semibold text-white backdrop-blur-xs">
                        <RiStarFill
                          className="size-3 text-amber-400"
                          aria-hidden
                        />
                        <span>{restaurant.external_rating.toFixed(1)}</span>
                      </div>
                    )}
                  </button>

                  <div className="flex flex-1 flex-col p-4">
                    <button
                      type="button"
                      onClick={() => setDetailTarget(restaurant)}
                      className="cursor-pointer text-left"
                    >
                      <h2 className="line-clamp-1 text-base font-bold text-foreground hover:underline">
                        {restaurant.name}
                      </h2>
                    </button>

                    <p className="mt-0.5 line-clamp-1 text-xs text-muted-foreground">
                      {restaurant.address_line1}
                      {restaurant.price_level !== null && (
                        <span className="ml-1.5 font-semibold text-foreground">
                          {"$".repeat(restaurant.price_level)}
                        </span>
                      )}
                    </p>

                    {restaurant.cuisines.length > 0 && (
                      <ul className="mt-2.5 flex flex-wrap gap-1">
                        {restaurant.cuisines.slice(0, 3).map((cuisine) => (
                          <li
                            key={cuisine}
                            className="rounded-full bg-secondary px-2 py-0.5 text-[11px] font-medium text-secondary-foreground"
                          >
                            {cuisine}
                          </li>
                        ))}
                      </ul>
                    )}

                    <div className="mt-auto flex items-center justify-between gap-2 pt-4">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setDetailTarget(restaurant)}
                      >
                        Details
                      </Button>

                      <Button
                        variant="outline"
                        size="sm"
                        disabled={isToggling || loadingMore}
                        onClick={() => void handleFlipSwipe(restaurant)}
                      >
                        {restaurant.liked ? (
                          <>
                            <RiCloseLine className="size-3.5" aria-hidden />
                            Remove
                          </>
                        ) : (
                          <>
                            <RiHeartFill
                              className="size-3.5 text-brand"
                              aria-hidden
                            />
                            Move to Liked
                          </>
                        )}
                      </Button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>

          {hasMore && (
            <div className="mt-6 flex justify-center">
              <Button
                variant="outline"
                onClick={() => void handleLoadMore()}
                disabled={loadingMore || togglingIds.size > 0}
              >
                {loadingMore ? "Loading…" : "Load more"}
              </Button>
            </div>
          )}
        </>
      )}

      <RestaurantDetailModal
        restaurant={detailTarget}
        onClose={() => setDetailTarget(null)}
      />
    </main>
  );
}
