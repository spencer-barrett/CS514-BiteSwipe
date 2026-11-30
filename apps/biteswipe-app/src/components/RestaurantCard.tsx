import { useState } from "react";
import { RiInformationLine, RiStarFill } from "@remixicon/react";
import type { Restaurant } from "@/lib/types";

export type SwipeFeedback = {
  direction: "like" | "pass";
  strength: number; // 0..1
};

type RestaurantCardProps = {
  restaurant: Restaurant;
  interactive?: boolean;
  swipeFeedback?: SwipeFeedback | null;
  onOpenDetails?: () => void;
};

export function RestaurantCard({
  restaurant,
  interactive = true,
  swipeFeedback = null,
  onOpenDetails,
}: RestaurantCardProps) {
  const photos = restaurant.photo_urls;
  const [photoIndex, setPhotoIndex] = useState(0);
  const activeIndex = photos.length > 0 ? photoIndex % photos.length : 0;
  const photo = photos[activeIndex];

  function prevPhoto() {
    if (photos.length <= 1) return;
    setPhotoIndex((i) => (i - 1 + photos.length) % photos.length);
  }

  function nextPhoto() {
    if (photos.length <= 1) return;
    setPhotoIndex((i) => (i + 1) % photos.length);
  }

  return (
    <article className="relative aspect-3/4 w-full overflow-hidden rounded-2xl bg-muted shadow-xl select-none">
      {photo ? (
        <img
          src={photo}
          alt={restaurant.name}
          className="absolute inset-0 h-full w-full object-cover"
          draggable={false}
          loading="eager"
        />
      ) : (
        /* 4 restaurants have no photos. */
        <div className="absolute inset-0 flex items-center justify-center bg-brand/10 p-8">
          <span className="text-center text-4xl font-black tracking-tight text-brand/40">
            {restaurant.name}
          </span>
        </div>
      )}

      {/* Top gradient for photo indicator bars and rating pill legibility */}
      <div className="pointer-events-none absolute inset-x-0 top-0 h-24 bg-linear-to-b from-black/55 to-transparent" />

      {/* Bottom gradient for text legibility */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-2/3 bg-linear-to-t from-black/90 via-black/50 to-transparent" />

      {/* Photo progress bars */}
      {photos.length > 1 && (
        <div
          className="pointer-events-none absolute inset-x-3 top-3 z-20 flex gap-1.5"
          aria-hidden
        >
          {photos.map((url, idx) => (
            <div
              key={`${url}-${idx}`}
              className="h-1 flex-1 overflow-hidden rounded-full bg-white/35"
            >
              <div
                className={
                  idx === activeIndex
                    ? "h-full w-full rounded-full bg-white"
                    : "h-full w-0"
                }
              />
            </div>
          ))}
        </div>
      )}

      {/* Invisible tap zones for cycling photos */}
      {interactive && photos.length > 1 && (
        <div className="absolute inset-x-0 top-0 bottom-28 z-10 grid grid-cols-2">
          <button
            type="button"
            onClick={prevPhoto}
            aria-label="Previous photo"
            className="h-full w-full cursor-pointer bg-transparent focus:outline-none"
          />
          <button
            type="button"
            onClick={nextPhoto}
            aria-label="Next photo"
            className="h-full w-full cursor-pointer bg-transparent focus:outline-none"
          />
        </div>
      )}

      {/* Rating badge */}
      {restaurant.external_rating !== null && (
        <div className="pointer-events-none absolute top-6 right-4 z-20 flex items-center gap-1 rounded-full bg-black/60 px-3 py-1 text-sm font-semibold text-white backdrop-blur-sm">
          <RiStarFill className="size-3.5 text-amber-400" aria-hidden />
          <span>{restaurant.external_rating.toFixed(1)}</span>
          <span className="font-normal text-white/70">
            ({restaurant.external_rating_count})
          </span>
        </div>
      )}

      {/* Drag swipe stamps */}
      {swipeFeedback && swipeFeedback.strength > 0.05 && (
        <div
          aria-hidden
          style={{ opacity: swipeFeedback.strength }}
          className={
            swipeFeedback.direction === "like"
              ? "pointer-events-none absolute top-14 left-5 z-30 -rotate-12 rounded-lg border-4 border-emerald-400 bg-black/35 px-3 py-1 text-2xl font-black tracking-wider text-emerald-400 backdrop-blur-[2px]"
              : "pointer-events-none absolute top-14 right-5 z-30 rotate-12 rounded-lg border-4 border-rose-400 bg-black/35 px-3 py-1 text-2xl font-black tracking-wider text-rose-400 backdrop-blur-[2px]"
          }
        >
          {swipeFeedback.direction === "like" ? "LIKE" : "PASS"}
        </div>
      )}

      <div className="absolute inset-x-0 bottom-0 z-20 p-6 text-white">
        <div className="flex items-end justify-between gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="text-3xl leading-tight font-black tracking-tight text-balance">
              {restaurant.name}
            </h2>

            <p className="mt-1 text-sm text-white/85">
              {restaurant.address_line1}
              {restaurant.price_level !== null && (
                <span className="ml-2 font-semibold text-white">
                  {"$".repeat(restaurant.price_level)}
                </span>
              )}
            </p>
          </div>

          {interactive && onOpenDetails && (
            <button
              type="button"
              onPointerDown={(e) => e.stopPropagation()}
              onClick={onOpenDetails}
              aria-label={`View details for ${restaurant.name}`}
              className="flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-full bg-white/20 text-white backdrop-blur-sm transition-colors hover:bg-white/30"
            >
              <RiInformationLine className="size-5" aria-hidden />
            </button>
          )}
        </div>

        {restaurant.cuisines.length > 0 && (
          <ul className="mt-3 flex flex-wrap gap-1.5">
            {restaurant.cuisines.slice(0, 4).map((cuisine) => (
              <li
                key={cuisine}
                className="rounded-full bg-white/15 px-2.5 py-1 text-xs font-medium backdrop-blur-sm"
              >
                {cuisine}
              </li>
            ))}
          </ul>
        )}
      </div>
    </article>
  );
}
