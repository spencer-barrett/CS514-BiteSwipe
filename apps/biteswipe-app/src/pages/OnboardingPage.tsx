import { useEffect, useRef, useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router";
import {
  RiArrowLeftLine,
  RiCheckLine,
  RiCloseLine,
  RiMapPinLine,
  RiRefreshLine,
  RiSearchLine,
} from "@remixicon/react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api";
import { useProfile } from "@/lib/profile-context";
import type {
  CuisineSummary,
  UserPreferencesUpdate,
  UserProfile,
} from "@/lib/types";

const TOP_CUISINE_COUNT = 20;
const PRICE_LEVELS = [1, 2, 3, 4] as const;
const RADIUS_OPTIONS = [2, 5, 10, 20, 30] as const;

type OnboardingLocationState = {
  from?: { pathname?: string; search?: string };
} | null;

function formatPriceRange(min: number | null, max: number | null): string {
  if (min === null && max === null) return "Any price";
  if (min !== null && max !== null) {
    return min === max
      ? "$".repeat(min)
      : `${"$".repeat(min)} – ${"$".repeat(max)}`;
  }
  if (min !== null) return `${"$".repeat(min)}+`;
  return `Up to ${"$".repeat(max!)}`;
}

export function OnboardingPage() {
  const { profile } = useProfile();
  if (!profile) return null;
  return <OnboardingForm key={profile.id} profile={profile} />;
}

function OnboardingForm({ profile }: { profile: UserProfile }) {
  const { setProfile } = useProfile();
  const navigate = useNavigate();
  const location = useLocation();

  const isEditing = profile.onboarding_completed;

  const [cuisines, setCuisines] = useState<CuisineSummary[]>([]);
  const [cuisinesLoading, setCuisinesLoading] = useState(true);
  const [cuisinesError, setCuisinesError] = useState<string | null>(null);
  const [cuisinesReloadKey, setCuisinesReloadKey] = useState(0);
  const [cuisineSearch, setCuisineSearch] = useState("");
  const [showAllCuisines, setShowAllCuisines] = useState(false);

  const [selectedCuisines, setSelectedCuisines] = useState<Set<string>>(
    () => new Set(profile.preferred_cuisines),
  );
  const [priceMin, setPriceMin] = useState<number | null>(
    profile.preferred_price_min,
  );
  const [priceMax, setPriceMax] = useState<number | null>(
    profile.preferred_price_max,
  );
  const [radiusMi, setRadiusMi] = useState<number | null>(
    profile.preferred_radius_mi,
  );
  const [homeLat, setHomeLat] = useState<number | null>(profile.home_lat);
  const [homeLng, setHomeLng] = useState<number | null>(profile.home_lng);

  const [locating, setLocating] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    apiFetch("/api/cuisines")
      .then(async (res) => {
        if (!res.ok) throw new Error(`Could not load cuisines (${res.status})`);
        return (await res.json()) as CuisineSummary[];
      })
      .then((data) => {
        if (!cancelled) {
          setCuisines(data);
          setCuisinesError(null);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setCuisinesError(
            err instanceof Error ? err.message : "Could not load cuisines",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setCuisinesLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [cuisinesReloadKey]);

  const from = (location.state as OnboardingLocationState)?.from;
  const redirectTo =
    from?.pathname &&
    from.pathname.startsWith("/") &&
    from.pathname !== "/login" &&
    from.pathname !== "/onboarding"
      ? `${from.pathname}${from.search ?? ""}`
      : "/";

  function handleBack() {
    const historyState = window.history.state as { idx?: unknown } | null;
    const hasInAppHistory =
      typeof historyState?.idx === "number" && historyState.idx > 0;
    void (hasInAppHistory ? navigate(-1) : navigate("/"));
  }

  function toggleCuisine(name: string) {
    setSelectedCuisines((prev) => {
      const next = new Set(prev);
      if (next.has(name)) {
        next.delete(name);
      } else if (next.size < 100) {
        next.add(name);
      }
      return next;
    });
  }

  function handlePriceClick(level: number) {
    if (priceMin === null || priceMax === null) {
      setPriceMin(level);
      setPriceMax(level);
      return;
    }
    if (priceMin === level && priceMax === level) {
      setPriceMin(null);
      setPriceMax(null);
      return;
    }
    if (level < priceMin) {
      setPriceMin(level);
      return;
    }
    if (level > priceMax) {
      setPriceMax(level);
      return;
    }
    // Clicking inside a multi-level range narrows to that single level.
    setPriceMin(level);
    setPriceMax(level);
  }

  function handleUseMyLocation() {
    if (!("geolocation" in navigator)) {
      setLocationError("Location is not supported by this browser.");
      return;
    }
    setLocating(true);
    setLocationError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        if (!mountedRef.current) return;
        setHomeLat(Number(pos.coords.latitude.toFixed(6)));
        setHomeLng(Number(pos.coords.longitude.toFixed(6)));
        setLocating(false);
      },
      (err) => {
        if (!mountedRef.current) return;
        if (err.code === err.PERMISSION_DENIED) {
          setLocationError(
            "Location permission was denied. You can still continue without it.",
          );
        } else if (err.code === err.TIMEOUT) {
          setLocationError("Location request timed out. Try again or skip.");
        } else {
          setLocationError("Could not determine your location right now.");
        }
        setLocating(false);
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    );
  }

  function clearLocation() {
    setHomeLat(null);
    setHomeLng(null);
    setLocationError(null);
  }

  async function savePreferences(payload: UserPreferencesUpdate) {
    if (submitting) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await apiFetch("/api/me/preferences", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        let message = `Could not save preferences (${res.status})`;
        try {
          const body = (await res.json()) as { detail?: unknown };
          if (typeof body.detail === "string") message = body.detail;
        } catch {
          // ignore non-JSON error body
        }
        throw new Error(message);
      }
      const updated = (await res.json()) as UserProfile;
      setProfile(updated);
      if (mountedRef.current) {
        void navigate(redirectTo, { replace: !isEditing });
      }
    } catch (err) {
      if (mountedRef.current) {
        setSubmitError(
          err instanceof Error ? err.message : "Could not save preferences",
        );
        setSubmitting(false);
      }
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void savePreferences({
      preferred_cuisines: Array.from(selectedCuisines),
      preferred_price_min: priceMin,
      preferred_price_max: priceMax,
      preferred_radius_mi: radiusMi,
      home_lat: homeLat,
      home_lng: homeLng,
    });
  }

  function handleSkip() {
    void savePreferences({
      preferred_cuisines: [],
      preferred_price_min: null,
      preferred_price_max: null,
      preferred_radius_mi: null,
      home_lat: null,
      home_lng: null,
    });
  }

  const trimmedSearch = cuisineSearch.trim().toLowerCase();
  const visibleCuisines = trimmedSearch
    ? cuisines.filter((c) => c.name.includes(trimmedSearch))
    : showAllCuisines
      ? cuisines
      : cuisines.filter(
          (c, idx) => idx < TOP_CUISINE_COUNT || selectedCuisines.has(c.name),
        );

  const hasLocation = homeLat !== null && homeLng !== null;

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center px-4 py-4">
      <div className="mb-3 flex items-end justify-between gap-3">
        <div>
          <div className="flex items-center gap-3">
            {isEditing && (
              <button
                type="button"
                onClick={handleBack}
                className="inline-flex cursor-pointer items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
              >
                <RiArrowLeftLine className="size-3.5" aria-hidden />
                <span>Back</span>
              </button>
            )}
            {!isEditing && (
              <p className="md:text-xl  sm:text-xs font-black tracking-tight text-foreground">
                <span className="text-brand">Bite</span>Swipe
              </p>
            )}
          </div>
          <h1 className="mt-0.5 text-2xl font-black tracking-tight text-foreground">
            {isEditing ? "Your taste preferences" : "Tell us what you crave"}
          </h1>
          <p className="text-xs text-muted-foreground">
            {isEditing
              ? "Update your favorite cuisines, budget, and distance anytime."
              : "Pick a few preferences to tailor your San Diego recommendations."}
          </p>
        </div>
      </div>

      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-2xl border border-border bg-card p-4 shadow-xs sm:p-5"
      >
        {/* 1. Preferred Cuisines */}
        <section className="space-y-2.5">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-baseline gap-2">
              <h2 className="text-sm font-bold text-foreground">
                Favorite cuisines
              </h2>
              {selectedCuisines.size > 0 ? (
                <div className="flex items-center gap-1.5 text-xs">
                  <span className="font-semibold text-brand">
                    {selectedCuisines.size} selected
                  </span>
                  <button
                    type="button"
                    onClick={() => setSelectedCuisines(new Set())}
                    className="cursor-pointer text-muted-foreground hover:text-foreground hover:underline"
                  >
                    Clear
                  </button>
                </div>
              ) : (
                <span className="text-xs text-muted-foreground">
                  Choose any
                </span>
              )}
            </div>

            <div className="relative w-full sm:w-64">
              <RiSearchLine
                className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground"
                aria-hidden
              />
              <Input
                type="search"
                value={cuisineSearch}
                onChange={(e) => setCuisineSearch(e.target.value)}
                placeholder="Search cuisines…"
                className="h-8 pl-8 text-xs"
                aria-label="Search cuisines"
              />
            </div>
          </div>

          {cuisinesLoading ? (
            <div className="flex flex-wrap gap-1.5">
              {Array.from({ length: 12 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-7 w-18 animate-pulse rounded-full bg-muted"
                />
              ))}
            </div>
          ) : cuisinesError ? (
            <div className="flex items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              <span>{cuisinesError}</span>
              <Button
                type="button"
                variant="outline"
                size="xs"
                onClick={() => {
                  setCuisinesLoading(true);
                  setCuisinesError(null);
                  setCuisinesReloadKey((k) => k + 1);
                }}
              >
                <RiRefreshLine className="size-3.5" aria-hidden />
                Retry
              </Button>
            </div>
          ) : visibleCuisines.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              No cuisines match "{cuisineSearch.trim()}".
            </p>
          ) : (
            <>
              <div
                className={
                  showAllCuisines && !trimmedSearch
                    ? "flex max-h-36 flex-wrap gap-1.5 overflow-y-auto pr-1"
                    : "flex flex-wrap gap-1.5"
                }
              >
                {visibleCuisines.map((cuisine) => {
                  const selected = selectedCuisines.has(cuisine.name);
                  return (
                    <button
                      key={cuisine.id}
                      type="button"
                      aria-pressed={selected}
                      onClick={() => toggleCuisine(cuisine.name)}
                      className={
                        selected
                          ? "inline-flex cursor-pointer items-center gap-1 rounded-full bg-brand px-3 py-1 text-xs font-semibold text-brand-foreground capitalize transition-colors hover:bg-brand/90"
                          : "inline-flex cursor-pointer items-center gap-1 rounded-full border border-border bg-background px-3 py-1 text-xs font-medium text-foreground capitalize transition-colors hover:bg-muted"
                      }
                    >
                      {selected && (
                        <RiCheckLine className="size-3" aria-hidden />
                      )}
                      <span>{cuisine.name}</span>
                    </button>
                  );
                })}
              </div>

              {!trimmedSearch && cuisines.length > TOP_CUISINE_COUNT && (
                <button
                  type="button"
                  onClick={() => setShowAllCuisines((s) => !s)}
                  className="cursor-pointer text-xs font-medium text-muted-foreground hover:text-foreground hover:underline"
                >
                  {showAllCuisines
                    ? "Show top cuisines"
                    : `Show all ${cuisines.length} cuisines`}
                </button>
              )}
            </>
          )}
        </section>

        {/* 2. Price Range & 3. Preferred Distance (side-by-side on sm+) */}
        <div className="grid grid-cols-1 gap-4 border-t border-border pt-4 sm:grid-cols-2 sm:gap-6">
          <section className="space-y-2">
            <div className="flex items-baseline justify-between gap-2">
              <h2 className="text-sm font-bold text-foreground">Price range</h2>
              <span className="text-xs font-semibold text-foreground">
                {formatPriceRange(priceMin, priceMax)}
              </span>
            </div>
            <p className="text-[11px] text-muted-foreground">
              Tap one tier or two tiers for a range.
            </p>

            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                aria-pressed={priceMin === null && priceMax === null}
                onClick={() => {
                  setPriceMin(null);
                  setPriceMax(null);
                }}
                className={
                  priceMin === null && priceMax === null
                    ? "cursor-pointer rounded-full bg-brand px-3 py-1 text-xs font-semibold text-brand-foreground transition-colors"
                    : "cursor-pointer rounded-full border border-border bg-background px-3 py-1 text-xs font-medium text-foreground transition-colors hover:bg-muted"
                }
              >
                Any
              </button>

              {PRICE_LEVELS.map((level) => {
                const hasPriceRange = priceMin !== null || priceMax !== null;
                const inRange =
                  hasPriceRange &&
                  level >= (priceMin ?? 1) &&
                  level <= (priceMax ?? 4);
                return (
                  <button
                    key={level}
                    type="button"
                    aria-pressed={inRange}
                    onClick={() => handlePriceClick(level)}
                    className={
                      inRange
                        ? "min-w-11 cursor-pointer rounded-full bg-brand px-3 py-1 text-xs font-semibold text-brand-foreground transition-colors"
                        : "min-w-11 cursor-pointer rounded-full border border-border bg-background px-3 py-1 text-xs font-medium text-foreground transition-colors hover:bg-muted"
                    }
                  >
                    {"$".repeat(level)}
                  </button>
                );
              })}
            </div>
          </section>

          <section className="space-y-2 border-t border-border pt-4 sm:border-t-0 sm:border-l sm:pt-0 sm:pl-6">
            <div className="flex items-baseline justify-between gap-2">
              <h2 className="text-sm font-bold text-foreground">
                Preferred distance
              </h2>
              <span className="text-xs font-semibold text-foreground">
                {radiusMi !== null ? `Within ${radiusMi} mi` : "Any distance"}
              </span>
            </div>

            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                aria-pressed={radiusMi === null}
                onClick={() => setRadiusMi(null)}
                className={
                  radiusMi === null
                    ? "cursor-pointer rounded-full bg-brand px-3 py-1 text-xs font-semibold text-brand-foreground transition-colors"
                    : "cursor-pointer rounded-full border border-border bg-background px-3 py-1 text-xs font-medium text-foreground transition-colors hover:bg-muted"
                }
              >
                Any
              </button>
              {RADIUS_OPTIONS.map((miles) => {
                const selected = radiusMi === miles;
                return (
                  <button
                    key={miles}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => setRadiusMi(miles)}
                    className={
                      selected
                        ? "cursor-pointer rounded-full bg-brand px-3 py-1 text-xs font-semibold text-brand-foreground transition-colors"
                        : "cursor-pointer rounded-full border border-border bg-background px-3 py-1 text-xs font-medium text-foreground transition-colors hover:bg-muted"
                    }
                  >
                    {miles} mi
                  </button>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-0.5">
              <Button
                type="button"
                variant="outline"
                size="xs"
                disabled={locating || submitting}
                onClick={handleUseMyLocation}
              >
                <RiMapPinLine className="size-3.5" aria-hidden />
                {locating
                  ? "Getting location…"
                  : hasLocation
                    ? "Update location"
                    : "Use my location"}
              </Button>

              {hasLocation && (
                <div className="inline-flex items-center gap-1 rounded-full bg-secondary px-2.5 py-0.5 text-[11px] text-secondary-foreground">
                  <span>
                    {homeLat.toFixed(2)}, {homeLng.toFixed(2)}
                  </span>
                  <button
                    type="button"
                    onClick={clearLocation}
                    aria-label="Clear saved location"
                    className="cursor-pointer rounded-full p-0.5 hover:bg-muted"
                  >
                    <RiCloseLine className="size-3" aria-hidden />
                  </button>
                </div>
              )}
            </div>

            {!hasLocation && radiusMi !== null && !locationError && (
              <p className="text-[11px] text-muted-foreground">
                Tap "Use my location" to set your starting point.
              </p>
            )}

            {locationError && (
              <p role="status" className="text-[11px] text-destructive">
                {locationError}
              </p>
            )}
          </section>
        </div>

        {submitError && (
          <p role="alert" className="text-xs text-destructive">
            {submitError}
          </p>
        )}

        <div className="flex items-center justify-between gap-3 border-t border-border pt-4">
          {!isEditing ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={submitting}
              onClick={handleSkip}
            >
              Skip for now
            </Button>
          ) : (
            <div />
          )}

          <Button
            type="submit"
            disabled={submitting}
            className="bg-brand px-5 text-brand-foreground hover:bg-brand/90"
          >
            {submitting
              ? "Saving…"
              : isEditing
                ? "Save preferences"
                : "Start discovering"}
          </Button>
        </div>
      </form>
    </main>
  );
}
