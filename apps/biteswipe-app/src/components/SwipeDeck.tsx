import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type MouseEvent,
  type PointerEvent,
} from "react";
import { Link } from "react-router";
import { RiRefreshLine } from "@remixicon/react";

import { RestaurantCard, type SwipeFeedback } from "./RestaurantCard";
import { RestaurantDetailModal } from "./RestaurantDetailModal";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api";
import type { Restaurant } from "@/lib/types";

const DECK_SIZE = 10;
const REFILL_AT = 3;
const SWIPE_THRESHOLD = 100;
const DRAG_CLICK_SLOP = 8;
const FLY_OUT_MS = 220;

type DragOffset = { x: number; y: number };

export function SwipeDeck() {
  const [deck, setDeck] = useState<Restaurant[]>([]);
  const [loading, setLoading] = useState(true);
  const [fetching, setFetching] = useState(false);
  const [exhausted, setExhausted] = useState(false);
  const [feedError, setFeedError] = useState<string | null>(null);
  const [swipeError, setSwipeError] = useState<string | null>(null);
  const [detailTarget, setDetailTarget] = useState<Restaurant | null>(null);

  // Drag & fly-out animation state
  const [dragOffset, setDragOffset] = useState<DragOffset>({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  const [exiting, setExiting] = useState<"like" | "pass" | null>(null);

  const seen = useRef<Set<number>>(new Set());
  const refilling = useRef(false);
  const pendingSwipes = useRef<Set<Promise<void>>>(new Set());
  const deckRef = useRef<Restaurant[]>([]);
  const exitingRef = useRef(false);
  const exitTimerRef = useRef<number | null>(null);

  const pointerStartRef = useRef<{ id: number; x: number; y: number } | null>(
    null,
  );
  const didDragRef = useRef(false);

  const setDeckBoth = useCallback((next: Restaurant[]) => {
    deckRef.current = next;
    setDeck(next);
  }, []);

  const loadMore = useCallback(async () => {
    if (refilling.current) return;
    refilling.current = true;
    setFetching(true);
    setFeedError(null);
    try {
      // Wait for any in-flight swipes to commit so /api/feed won't return
      // restaurants that were just swiped off the deck.
      if (pendingSwipes.current.size > 0) {
        await Promise.allSettled([...pendingSwipes.current]);
      }

      const res = await apiFetch(`/api/feed?limit=${DECK_SIZE}`);
      if (!res.ok) throw new Error(`Could not load feed (${res.status})`);
      const batch: Restaurant[] = await res.json();

      const inDeck = new Set(deckRef.current.map((r) => r.id));
      const fresh = batch.filter(
        (r) => !seen.current.has(r.id) && !inDeck.has(r.id),
      );

      const nextDeck = [...deckRef.current, ...fresh];
      setDeckBoth(nextDeck);

      if (batch.length === 0) {
        setExhausted(true);
      } else if (nextDeck.length === 0 && fresh.length === 0) {
        setFeedError("Could not load new restaurants. Please try again.");
      }
    } catch (err) {
      setFeedError(
        err instanceof Error ? err.message : "Could not load restaurants",
      );
    } finally {
      refilling.current = false;
      setFetching(false);
      setLoading(false);
    }
  }, [setDeckBoth]);

  useEffect(() => {
    void loadMore();
  }, [loadMore]);

  useEffect(() => {
    return () => {
      if (exitTimerRef.current !== null) {
        window.clearTimeout(exitTimerRef.current);
      }
    };
  }, []);

  const triggerSwipe = useCallback(
    (liked: boolean) => {
      const card = deckRef.current[0];
      if (exitingRef.current || !card) return;

      exitingRef.current = true;
      pointerStartRef.current = null;
      didDragRef.current = false;
      setIsDragging(false);
      setExiting(liked ? "like" : "pass");
      setDragOffset({ x: liked ? 480 : -480, y: 24 });

      // Record the swipe immediately so navigating away during the fly-out
      // animation cannot drop the request, and clear any prior refill error so
      // the next refill attempt can proceed.
      seen.current.add(card.id);
      setFeedError(null);
      setSwipeError(null);

      const request = apiFetch("/api/swipes", {
        method: "POST",
        body: JSON.stringify({ restaurant_id: card.id, liked }),
      })
        .then((res) => {
          if (!res.ok) throw new Error(`swipe failed: ${res.status}`);
        })
        .catch(() => {
          seen.current.delete(card.id);
          setExhausted(false);
          setSwipeError("A swipe didn't save — try again later.");
        })
        .finally(() => {
          pendingSwipes.current.delete(request);
        });

      pendingSwipes.current.add(request);

      exitTimerRef.current = window.setTimeout(() => {
        setDeckBoth(deckRef.current.filter((r) => r.id !== card.id));
        setExiting(null);
        setDragOffset({ x: 0, y: 0 });
        exitingRef.current = false;
        exitTimerRef.current = null;
      }, FLY_OUT_MS);
    },
    [setDeckBoth],
  );

  // Refill when running low on cards (skip when in an error state so we don't spin).
  useEffect(() => {
    if (!loading && !exhausted && !feedError && deck.length <= REFILL_AT) {
      void loadMore();
    }
  }, [deck.length, loading, exhausted, feedError, loadMore]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (detailTarget) return;
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (event.key === "ArrowLeft") triggerSwipe(false);
      if (event.key === "ArrowRight") triggerSwipe(true);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [triggerSwipe, detailTarget]);

  function handlePointerDown(event: PointerEvent<HTMLDivElement>) {
    if (exitingRef.current) return;
    if (event.pointerType === "mouse" && event.button !== 0) return;

    // Wait to capture the pointer until movement crosses DRAG_CLICK_SLOP so
    // short taps still deliver click events to the photo-switcher buttons.
    pointerStartRef.current = {
      id: event.pointerId,
      x: event.clientX,
      y: event.clientY,
    };
    didDragRef.current = false;
  }

  function handlePointerMove(event: PointerEvent<HTMLDivElement>) {
    if (exitingRef.current) return;
    const start = pointerStartRef.current;
    if (!start || start.id !== event.pointerId) return;

    if (event.pointerType === "mouse" && event.buttons === 0) {
      pointerStartRef.current = null;
      setIsDragging(false);
      setDragOffset({ x: 0, y: 0 });
      return;
    }

    const dx = event.clientX - start.x;
    const dy = event.clientY - start.y;

    if (!didDragRef.current) {
      if (Math.hypot(dx, dy) < DRAG_CLICK_SLOP) return;
      didDragRef.current = true;
      setIsDragging(true);
      event.currentTarget.setPointerCapture(event.pointerId);
    }

    setDragOffset({ x: dx, y: dy });
  }

  function finishPointer(event: PointerEvent<HTMLDivElement>, cancelled: boolean) {
    const start = pointerStartRef.current;
    if (!start || start.id !== event.pointerId) return;

    const dx = event.clientX - start.x;
    const wasDragging = didDragRef.current;
    pointerStartRef.current = null;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }

    if (exitingRef.current) return;

    setIsDragging(false);

    if (!cancelled && wasDragging && Math.abs(dx) >= SWIPE_THRESHOLD) {
      triggerSwipe(dx > 0);
    } else {
      setDragOffset({ x: 0, y: 0 });
    }
  }

  function handleClickCapture(event: MouseEvent<HTMLDivElement>) {
    if (didDragRef.current) {
      event.preventDefault();
      event.stopPropagation();
      didDragRef.current = false;
    }
  }

  function handleRetry() {
    setLoading(true);
    void loadMore();
  }

  const current = deck[0];
  const next = deck[1];

  if (!current && (loading || fetching)) {
    return (
      <div className="mx-auto w-full max-w-sm">
        <div className="aspect-3/4 w-full animate-pulse rounded-2xl bg-muted" />
      </div>
    );
  }

  if (!current && feedError) {
    return (
      <div className="mx-auto flex w-full max-w-sm flex-col items-center gap-3 py-16 text-center">
        <p className="text-xl font-semibold text-foreground">
          Couldn't load restaurants
        </p>
        <p className="text-sm text-muted-foreground">{feedError}</p>
        <Button onClick={handleRetry} className="mt-2">
          <RiRefreshLine className="size-4" aria-hidden />
          Try again
        </Button>
      </div>
    );
  }

  if (!current) {
    return (
      <div className="mx-auto flex w-full max-w-sm flex-col items-center gap-3 py-16 text-center">
        <p className="text-xl font-semibold text-foreground">
          That's everywhere
        </p>
        <p className="text-sm text-muted-foreground">
          You've swiped through every restaurant we have.
        </p>
        {swipeError && (
          <p role="status" className="text-xs text-destructive">
            {swipeError}
          </p>
        )}
        <Link
          to="/saved"
          className="mt-2 inline-flex h-9 items-center justify-center rounded-4xl bg-brand px-5 text-sm font-medium text-brand-foreground transition-colors hover:bg-brand/90"
        >
          View saved restaurants
        </Link>
      </div>
    );
  }

  const dragProgress = Math.min(Math.abs(dragOffset.x) / SWIPE_THRESHOLD, 1);
  const swipeFeedback: SwipeFeedback | null =
    exiting !== null
      ? { direction: exiting, strength: 1 }
      : dragOffset.x !== 0
        ? {
            direction: dragOffset.x > 0 ? "like" : "pass",
            strength: dragProgress,
          }
        : null;

  const rotation = dragOffset.x * 0.04;
  const nextScale = 0.95 + dragProgress * 0.05;
  const nextOpacity = 0.45 + dragProgress * 0.55;

  return (
    <div className="mx-auto w-full max-w-sm">
      <div className="relative">
        {next && (
          <div
            className="pointer-events-none absolute inset-0"
            style={{
              transform: `scale(${nextScale})`,
              opacity: nextOpacity,
              transition: isDragging
                ? "none"
                : "transform 200ms ease-out, opacity 200ms ease-out",
            }}
            aria-hidden
          >
            <RestaurantCard
              key={next.id}
              restaurant={next}
              interactive={false}
            />
          </div>
        )}

        <div
          key={current.id}
          className="relative touch-none cursor-grab active:cursor-grabbing"
          style={{
            transform: `translate3d(${dragOffset.x}px, ${dragOffset.y * 0.25}px, 0) rotate(${rotation}deg)`,
            opacity: exiting ? 0 : 1,
            transition: isDragging
              ? "none"
              : `transform ${FLY_OUT_MS}ms ease-out, opacity ${FLY_OUT_MS}ms ease-out`,
          }}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={(e) => finishPointer(e, false)}
          onPointerCancel={(e) => finishPointer(e, true)}
          onClickCapture={handleClickCapture}
        >
          <RestaurantCard
            restaurant={current}
            swipeFeedback={swipeFeedback}
            onOpenDetails={() => setDetailTarget(current)}
          />
        </div>
      </div>

      <div className="mt-6 flex justify-center gap-4">
        <Button
          variant="outline"
          size="lg"
          className="min-w-32"
          disabled={exiting !== null}
          onClick={() => triggerSwipe(false)}
          aria-label={`Pass on ${current.name}`}
        >
          I'll Pass
        </Button>
        <Button
          size="lg"
          className="min-w-32 bg-brand text-brand-foreground hover:bg-brand/90"
          disabled={exiting !== null}
          onClick={() => triggerSwipe(true)}
          aria-label={`Save ${current.name}`}
        >
          Like
        </Button>
      </div>

      <p className="mt-3 text-center text-xs text-muted-foreground">
        Drag card or use ← and → to swipe
      </p>

      {(swipeError || feedError) && (
        <p
          role="status"
          className="mt-2 text-center text-xs text-destructive"
        >
          {swipeError ?? feedError}
        </p>
      )}

      <RestaurantDetailModal
        restaurant={detailTarget}
        onClose={() => setDetailTarget(null)}
      />
    </div>
  );
}
