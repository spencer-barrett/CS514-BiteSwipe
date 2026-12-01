import { useEffect, useState } from "react";
import {
  RiArrowLeftSLine,
  RiArrowRightSLine,
  RiExternalLinkLine,
  RiGlobalLine,
  RiMapPinLine,
  RiPhoneLine,
  RiStarFill,
  RiTimeLine,
} from "@remixicon/react";
import { apiFetch } from "@/lib/api";
import {
  buildWeeklySchedule,
  getRestaurantDayOfWeek,
  isOpenNow,
} from "@/lib/hours";
import type { Restaurant, RestaurantDetail } from "@/lib/types";

type RestaurantDetailContentProps = {
  restaurantId: number;
  initialSummary?: Restaurant;
};

function safeWebsiteHref(website: string): string {
  const trimmed = website.trim();
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  return `https://${trimmed}`;
}

function mapsHref(r: Restaurant): string {
  const query = `${r.name}, ${r.address_line1}, ${r.city}, ${r.state}`;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`;
}

export function RestaurantDetailContent({
  restaurantId,
  initialSummary,
}: RestaurantDetailContentProps) {
  const [detail, setDetail] = useState<RestaurantDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [photoIndex, setPhotoIndex] = useState(0);

  useEffect(() => {
    let cancelled = false;

    apiFetch(`/api/restaurants/${restaurantId}`)
      .then(async (res) => {
        if (res.status === 404) throw new Error("Restaurant not found.");
        if (!res.ok) throw new Error(`Failed to load details (${res.status})`);
        return (await res.json()) as RestaurantDetail;
      })
      .then((data) => {
        if (!cancelled) {
          setDetail(data);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Could not load restaurant.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [restaurantId]);

  const display: Restaurant | null = detail ?? initialSummary ?? null;

  if (!display && loading) {
    return (
      <div className="space-y-4">
        <div className="aspect-16/10 w-full animate-pulse rounded-xl bg-muted" />
        <div className="h-7 w-2/3 animate-pulse rounded bg-muted" />
        <div className="h-4 w-1/2 animate-pulse rounded bg-muted" />
      </div>
    );
  }

  if (!display && error) {
    return (
      <div className="py-12 text-center">
        <p className="text-base font-medium text-foreground">{error}</p>
      </div>
    );
  }

  if (!display) return null;

  const photos = display.photo_urls;
  const activeIndex = photos.length > 0 ? photoIndex % photos.length : 0;
  const activePhoto = photos[activeIndex];
  const openStatus = detail ? isOpenNow(detail.hours) : null;
  const schedule = detail ? buildWeeklySchedule(detail.hours) : [];
  const todayDow = getRestaurantDayOfWeek();

  const fullAddress = detail?.zip
    ? `${display.address_line1}, ${display.city}, ${display.state} ${detail.zip}`
    : `${display.address_line1}, ${display.city}, ${display.state}`;

  return (
    <div className="space-y-5">
      {/* Photo gallery */}
      <div className="relative aspect-16/10 w-full overflow-hidden rounded-xl bg-muted">
        {activePhoto ? (
          <img
            src={activePhoto}
            alt={display.name}
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center bg-brand/10 p-6">
            <span className="text-center text-3xl font-black tracking-tight text-brand/40">
              {display.name}
            </span>
          </div>
        )}

        {photos.length > 1 && (
          <>
            <button
              type="button"
              onClick={() =>
                setPhotoIndex((i) => (i - 1 + photos.length) % photos.length)
              }
              aria-label="Previous photo"
              className="absolute top-1/2 left-2 -translate-y-1/2 cursor-pointer rounded-full bg-black/60 p-1.5 text-white backdrop-blur-sm transition-colors hover:bg-black/80"
            >
              <RiArrowLeftSLine className="size-5" aria-hidden />
            </button>
            <button
              type="button"
              onClick={() => setPhotoIndex((i) => (i + 1) % photos.length)}
              aria-label="Next photo"
              className="absolute top-1/2 right-2 -translate-y-1/2 cursor-pointer rounded-full bg-black/60 p-1.5 text-white backdrop-blur-sm transition-colors hover:bg-black/80"
            >
              <RiArrowRightSLine className="size-5" aria-hidden />
            </button>
            <div className="absolute bottom-2.5 left-1/2 flex -translate-x-1/2 gap-1.5 rounded-full bg-black/45 px-2.5 py-1 backdrop-blur-sm">
              {photos.map((url, idx) => (
                <button
                  key={`${url}-${idx}`}
                  type="button"
                  onClick={() => setPhotoIndex(idx)}
                  aria-label={`Photo ${idx + 1}`}
                  className={
                    idx === activeIndex
                      ? "size-2 cursor-pointer rounded-full bg-white"
                      : "size-2 cursor-pointer rounded-full bg-white/40 hover:bg-white/70"
                  }
                />
              ))}
            </div>
          </>
        )}
      </div>

      {/* Title, rating, price, open badge, cuisines */}
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h2 className="text-2xl leading-tight font-black tracking-tight text-foreground">
            {display.name}
          </h2>
          {openStatus !== null && (
            <span
              className={
                openStatus
                  ? "rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 dark:text-emerald-400"
                  : "rounded-full bg-muted px-2.5 py-0.5 text-xs font-semibold text-muted-foreground"
              }
            >
              {openStatus ? "Open now" : "Closed"}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
          {display.external_rating !== null && (
            <span className="inline-flex items-center gap-1 font-semibold text-foreground">
              <RiStarFill className="size-4 text-amber-500" aria-hidden />
              {display.external_rating.toFixed(1)}
              <span className="font-normal text-muted-foreground">
                ({display.external_rating_count})
              </span>
            </span>
          )}
          {display.price_level !== null && (
            <span className="font-semibold text-foreground">
              {"$".repeat(display.price_level)}
            </span>
          )}
        </div>

        {display.cuisines.length > 0 && (
          <ul className="flex flex-wrap gap-1.5 pt-1">
            {display.cuisines.map((cuisine) => (
              <li
                key={cuisine}
                className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground"
              >
                {cuisine}
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Contact & location */}
      <div className="space-y-2.5 border-t border-border pt-4 text-sm">
        <div className="flex items-start gap-2.5">
          <RiMapPinLine
            className="mt-0.5 size-4 shrink-0 text-muted-foreground"
            aria-hidden
          />
          <a
            href={mapsHref(display)}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-foreground hover:underline"
          >
            <span>{fullAddress}</span>
            <RiExternalLinkLine
              className="size-3.5 shrink-0 text-muted-foreground"
              aria-hidden
            />
          </a>
        </div>

        {detail?.phone && (
          <div className="flex items-center gap-2.5">
            <RiPhoneLine
              className="size-4 shrink-0 text-muted-foreground"
              aria-hidden
            />
            <a
              href={`tel:${detail.phone}`}
              className="text-foreground hover:underline"
            >
              {detail.phone}
            </a>
          </div>
        )}

        {detail?.website && (
          <div className="flex items-center gap-2.5">
            <RiGlobalLine
              className="size-4 shrink-0 text-muted-foreground"
              aria-hidden
            />
            <a
              href={safeWebsiteHref(detail.website)}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-w-0 items-center gap-1 truncate text-foreground hover:underline"
            >
              <span className="truncate">{detail.website}</span>
              <RiExternalLinkLine
                className="size-3.5 shrink-0 text-muted-foreground"
                aria-hidden
              />
            </a>
          </div>
        )}
      </div>

      {/* Weekly hours */}
      <div className="border-t border-border pt-4">
        <div className="mb-2.5 flex items-center gap-2 text-sm font-semibold text-foreground">
          <RiTimeLine className="size-4 text-muted-foreground" aria-hidden />
          <span>Hours</span>
        </div>

        {loading && !detail ? (
          <div className="space-y-2">
            <div className="h-4 w-3/4 animate-pulse rounded bg-muted" />
            <div className="h-4 w-2/3 animate-pulse rounded bg-muted" />
            <div className="h-4 w-1/2 animate-pulse rounded bg-muted" />
          </div>
        ) : error ? (
          <p className="text-sm text-destructive">{error}</p>
        ) : detail && detail.hours.length > 0 ? (
          <dl className="space-y-1.5 text-sm">
            {schedule.map((day) => {
              const isToday = day.dayOfWeek === todayDow;
              return (
                <div
                  key={day.dayOfWeek}
                  className={
                    isToday
                      ? "flex justify-between gap-4 font-semibold text-foreground"
                      : "flex justify-between gap-4 text-muted-foreground"
                  }
                >
                  <dt>{day.dayName}</dt>
                  <dd className="text-right">
                    {day.intervals.length > 0
                      ? day.intervals.join(", ")
                      : "Closed"}
                  </dd>
                </div>
              );
            })}
          </dl>
        ) : (
          <p className="text-sm text-muted-foreground">Hours unavailable.</p>
        )}
      </div>
    </div>
  );
}
