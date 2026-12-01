"""Fetch open San Diego restaurants from the Yelp Places API and emit clean CSVs.

Produces the five CSVs consumed by `biteswipe_api.scripts.seed` (`cuisines.csv`,
`restaurants.csv`, `restaurant_cuisines.csv`, `restaurant_photos.csv`,
`restaurant_hours.csv`) plus a summary `report.txt`.

Usage (from `apps/backend/api`):
    uv run python -m biteswipe_api.scripts.fetch_yelp data/clean
    uv run python -m biteswipe_api.scripts.fetch_yelp data/clean --target 550 --max-calls 700
    uv run python -m biteswipe_api.scripts.fetch_yelp data/clean --clean-only

Every Search and Business Details JSON response is cached on disk under
`data/yelp_cache/` (gitignored), so interrupted runs resume without re-spending
Yelp API quota. `--max-calls` acts as a hard ceiling on live HTTP requests per
run to protect the monthly API limit.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit, urlunsplit

import httpx
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from biteswipe_api.config import ENV_FILE

YELP_API_BASE = "https://api.yelp.com/v3"
SEARCH_PAGE_SIZE = 50
YELP_MAX_SEARCH_OFFSET = 200  # Yelp caps offset + limit at 240; 200 + 40 or 4 pages of 50 = 200.

# San Diego County bounding box used to drop mis-geocoded records.
SD_LAT_MIN = 32.4
SD_LAT_MAX = 33.4
SD_LNG_MIN = -117.7
SD_LNG_MAX = -116.7

GENERIC_CUISINES = frozenset({"restaurants"})

CUISINE_FIELDS = ("id", "name")
RESTAURANT_FIELDS = (
    "id",
    "name",
    "address_line1",
    "city",
    "state",
    "zip",
    "lat",
    "lng",
    "price_level",
    "external_rating",
    "external_rating_count",
    "phone",
    "website",
    "google_place_id",
    "source_id",
)
RESTAURANT_CUISINE_FIELDS = ("restaurant_id", "cuisine_id")
RESTAURANT_PHOTO_FIELDS = ("restaurant_id", "photo_ref", "position", "url")
RESTAURANT_HOUR_FIELDS = (
    "restaurant_id",
    "day_of_week",
    "open_time",
    "close_time",
    "closes_next_day",
)


@dataclass(frozen=True)
class Neighborhood:
    name: str
    lat: float
    lng: float
    radius_m: int


SAN_DIEGO_NEIGHBORHOODS: tuple[Neighborhood, ...] = (
    Neighborhood("downtown", 32.7157, -117.1611, 3500),
    Neighborhood("north_park", 32.7480, -117.1300, 3500),
    Neighborhood("hillcrest", 32.7484, -117.1636, 3000),
    Neighborhood("pacific_beach", 32.7978, -117.2403, 4000),
    Neighborhood("la_jolla", 32.8473, -117.2742, 4500),
    Neighborhood("convoy", 32.8256, -117.1552, 4000),
    Neighborhood("ocean_beach", 32.7495, -117.2470, 4000),
    Neighborhood("mission_valley", 32.7681, -117.1656, 4500),
    Neighborhood("sdsu_college", 32.7757, -117.0719, 5000),
    Neighborhood("carmel_valley", 32.9445, -117.2340, 6000),
)


class YelpSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    yelp_api_key: SecretStr | None = None


@dataclass
class FetchStats:
    search_calls: int = 0
    detail_calls: int = 0
    search_cache_hits: int = 0
    detail_cache_hits: int = 0
    budget_exhausted: bool = False

    @property
    def total_calls(self) -> int:
        return self.search_calls + self.detail_calls


@dataclass
class CleanedTables:
    cuisines: list[dict[str, object]]
    restaurants: list[dict[str, object]]
    restaurant_cuisines: list[dict[str, object]]
    restaurant_photos: list[dict[str, object]]
    restaurant_hours: list[dict[str, object]]
    read_count: int
    kept_count: int
    dropped_counts: dict[str, int]


# --------------------------------------------------------------------------
# Pure parsing and cleaning helpers
# --------------------------------------------------------------------------


def _as_nonempty_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _as_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _as_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def _as_mapping(value: object) -> Mapping[str, object]:
    if isinstance(value, Mapping):
        return cast("Mapping[str, object]", value)
    return {}


def parse_yelp_price(price: object) -> int | None:
    """Convert Yelp price strings (`$`..`$$$$`) to `1..4`."""
    raw = _as_nonempty_str(price)
    if raw is None:
        return None
    if set(raw) == {"$"} and 1 <= len(raw) <= 4:
        return len(raw)
    return None


def parse_yelp_time(hhmm: object) -> tuple[str, bool] | None:
    """Convert Yelp `HHMM` string (e.g. `'1100'`, `'2400'`) to `(HH:MM:SS, wrapped_midnight)`."""
    raw = _as_nonempty_str(hhmm)
    if raw is None or len(raw) != 4 or not raw.isdigit():
        return None
    hour = int(raw[:2])
    minute = int(raw[2:])
    if hour == 24 and minute == 0:
        return ("00:00:00", True)
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return (f"{hour:02d}:{minute:02d}:00", False)
    return None


def parse_yelp_hours(hours_blocks: object) -> list[dict[str, object]]:
    """Extract normalized `restaurant_hours` rows from Yelp's `hours` payload.

    Yelp encodes `day` as `0 = Monday .. 6 = Sunday`. Our schema stores
    `day_of_week` as `0 = Sunday .. 6 = Saturday`, so `(day + 1) % 7` maps
    between them.
    """
    if not isinstance(hours_blocks, list):
        return []

    regular_entries: list[object] = []
    for raw_block in cast("list[object]", hours_blocks):
        block = _as_mapping(raw_block)
        if block.get("hours_type") == "REGULAR":
            raw_open = block.get("open")
            if isinstance(raw_open, list):
                regular_entries = cast("list[object]", raw_open)
            break

    seen: set[tuple[int, str, str, bool]] = set()
    rows: list[dict[str, object]] = []
    for raw_entry in regular_entries:
        entry = _as_mapping(raw_entry)
        yelp_day = _as_int(entry.get("day"))
        if yelp_day is None or not (0 <= yelp_day <= 6):
            continue
        start_parsed = parse_yelp_time(entry.get("start"))
        end_parsed = parse_yelp_time(entry.get("end"))
        if start_parsed is None or end_parsed is None:
            continue

        open_time, _ = start_parsed
        close_time, end_wrapped = end_parsed
        is_overnight = bool(entry.get("is_overnight")) or (end_wrapped and open_time != "00:00:00")
        day_of_week = (yelp_day + 1) % 7

        key = (day_of_week, open_time, close_time, is_overnight)
        if key in seen:
            continue
        seen.add(key)
        rows.append(
            {
                "day_of_week": day_of_week,
                "open_time": open_time,
                "close_time": close_time,
                "closes_next_day": is_overnight,
            }
        )

    rows.sort(key=lambda r: (int(str(r["day_of_week"])), str(r["open_time"]), str(r["close_time"])))
    return rows


def extract_cuisines(categories: object) -> list[str]:
    """Return deduplicated, lowercased cuisine titles from Yelp `categories`."""
    if not isinstance(categories, list):
        return []

    seen: set[str] = set()
    result: list[str] = []
    for raw_cat in cast("list[object]", categories):
        cat = _as_mapping(raw_cat)
        title = _as_nonempty_str(cat.get("title"))
        if title is None:
            continue
        normalized = title.lower()
        if normalized in GENERIC_CUISINES or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return result


def extract_photo_urls(detail: Mapping[str, object], *, max_photos: int = 3) -> list[str]:
    """Return up to `max_photos` deduplicated HTTP(S) photo URLs from a Yelp record."""
    candidates: list[str] = []
    raw_photos = detail.get("photos")
    if isinstance(raw_photos, list):
        for item in cast("list[object]", raw_photos):
            url = _as_nonempty_str(item)
            if url is not None:
                candidates.append(url)

    image_url = _as_nonempty_str(detail.get("image_url"))
    if image_url is not None:
        candidates.append(image_url)

    seen: set[str] = set()
    urls: list[str] = []
    for url in candidates:
        if not (url.startswith("https://") or url.startswith("http://")):
            continue
        if url in seen:
            continue
        seen.add(url)
        urls.append(url)
        if len(urls) >= max_photos:
            break
    return urls


def clean_yelp_url(url: object) -> str | None:
    """Strip tracking query parameters from a Yelp business URL."""
    raw = _as_nonempty_str(url)
    if raw is None:
        return None
    parts = urlsplit(raw)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return None
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _is_valid_sd_candidate(business: Mapping[str, object]) -> tuple[bool, str]:
    """Check whether a raw Yelp record passes basic open & San Diego location filters."""
    if bool(business.get("is_closed")):
        return (False, "closed")

    name = _as_nonempty_str(business.get("name"))
    if name is None:
        return (False, "missing_name")

    location = _as_mapping(business.get("location"))
    address1 = _as_nonempty_str(location.get("address1"))
    city = _as_nonempty_str(location.get("city"))
    state = _as_nonempty_str(location.get("state"))
    if address1 is None or city is None or state is None:
        return (False, "missing_address")
    if state.upper() != "CA":
        return (False, "non_ca_state")

    coords = _as_mapping(business.get("coordinates"))
    lat = _as_float(coords.get("latitude"))
    lng = _as_float(coords.get("longitude"))
    if lat is None or lng is None:
        return (False, "missing_coords")
    if not (SD_LAT_MIN <= lat <= SD_LAT_MAX and SD_LNG_MIN <= lng <= SD_LNG_MAX):
        return (False, "coords_out_of_sd_bounds")

    return (True, "ok")


def clean_yelp_businesses(
    businesses: Sequence[Mapping[str, object]],
    *,
    keep_source_urls: bool = False,
    max_photos: int = 3,
) -> CleanedTables:
    """Validate, deduplicate, and normalize Yelp business details into relational tables."""
    dropped: Counter[str] = Counter()
    valid_records: list[tuple[tuple[str, str, str], Mapping[str, object]]] = []
    seen_name_addr: set[tuple[str, str]] = set()

    for biz in businesses:
        ok, reason = _is_valid_sd_candidate(biz)
        if not ok:
            dropped[reason] += 1
            continue

        name = _as_nonempty_str(biz.get("name")) or ""
        location = _as_mapping(biz.get("location"))
        address1 = _as_nonempty_str(location.get("address1")) or ""
        dedupe_key = (name.lower(), address1.lower())
        if dedupe_key in seen_name_addr:
            dropped["duplicate_name_address"] += 1
            continue
        seen_name_addr.add(dedupe_key)

        source_id = _as_nonempty_str(biz.get("id")) or ""
        valid_records.append(((name.lower(), address1.lower(), source_id), biz))

    valid_records.sort(key=lambda item: item[0])

    cuisine_names: set[str] = set()
    per_biz_cuisines: list[list[str]] = []
    for _, biz in valid_records:
        cuisines = extract_cuisines(biz.get("categories"))
        per_biz_cuisines.append(cuisines)
        cuisine_names.update(cuisines)

    sorted_cuisines = sorted(cuisine_names)
    cuisine_id_by_name = {name: idx for idx, name in enumerate(sorted_cuisines, start=1)}
    cuisine_rows: list[dict[str, object]] = [
        {"id": idx, "name": name} for idx, name in enumerate(sorted_cuisines, start=1)
    ]

    restaurant_rows: list[dict[str, object]] = []
    link_rows: list[dict[str, object]] = []
    photo_rows: list[dict[str, object]] = []
    hour_rows: list[dict[str, object]] = []

    for restaurant_id, ((_, biz), cuisines) in enumerate(
        zip(valid_records, per_biz_cuisines, strict=True), start=1
    ):
        location = _as_mapping(biz.get("location"))
        coords = _as_mapping(biz.get("coordinates"))
        lat = _as_float(coords.get("latitude"))
        lng = _as_float(coords.get("longitude"))
        assert lat is not None and lng is not None

        zip_code = _as_nonempty_str(location.get("zip_code"))
        if zip_code is not None:
            zip_code = zip_code[:10]

        phone = _as_nonempty_str(biz.get("phone"))
        if phone is not None:
            phone = phone[:20]

        rating_val = _as_float(biz.get("rating"))
        rating_str = ""
        if rating_val is not None and 0.0 <= rating_val <= 5.0:
            rating_str = f"{rating_val:.1f}"

        review_count = _as_int(biz.get("review_count"))
        if review_count is None or review_count < 0:
            review_count = 0

        price_level = parse_yelp_price(biz.get("price"))

        restaurant_rows.append(
            {
                "id": restaurant_id,
                "name": _as_nonempty_str(biz.get("name")) or "",
                "address_line1": _as_nonempty_str(location.get("address1")) or "",
                "city": _as_nonempty_str(location.get("city")) or "",
                "state": (_as_nonempty_str(location.get("state")) or "CA").upper()[:2],
                "zip": zip_code or "",
                "lat": f"{lat:.6f}",
                "lng": f"{lng:.6f}",
                "price_level": "" if price_level is None else price_level,
                "external_rating": rating_str,
                "external_rating_count": review_count,
                "phone": phone or "",
                "website": clean_yelp_url(biz.get("url")) or "",
                "google_place_id": "",
                "source_id": _as_nonempty_str(biz.get("id")) or "",
            }
        )

        for cuisine_name in cuisines:
            link_rows.append(
                {
                    "restaurant_id": restaurant_id,
                    "cuisine_id": cuisine_id_by_name[cuisine_name],
                }
            )

        for position, photo_url in enumerate(extract_photo_urls(biz, max_photos=max_photos)):
            photo_rows.append(
                {
                    "restaurant_id": restaurant_id,
                    "photo_ref": photo_url,
                    "position": position,
                    "url": photo_url if keep_source_urls else "",
                }
            )

        for hour in parse_yelp_hours(biz.get("hours")):
            hour_rows.append(
                {
                    "restaurant_id": restaurant_id,
                    "day_of_week": hour["day_of_week"],
                    "open_time": hour["open_time"],
                    "close_time": hour["close_time"],
                    "closes_next_day": hour["closes_next_day"],
                }
            )

    return CleanedTables(
        cuisines=cuisine_rows,
        restaurants=restaurant_rows,
        restaurant_cuisines=link_rows,
        restaurant_photos=photo_rows,
        restaurant_hours=hour_rows,
        read_count=len(businesses),
        kept_count=len(restaurant_rows),
        dropped_counts=dict(sorted(dropped.items())),
    )


def format_report(tables: CleanedTables, stats: FetchStats | None = None) -> str:
    """Build a human-readable summary report written alongside the clean CSVs."""
    lines = [
        "=" * 68,
        "YELP INGESTION & CLEANING REPORT",
        "=" * 68,
        f"read:    {tables.read_count} records",
        f"kept:    {tables.kept_count}",
        f"dropped: {tables.read_count - tables.kept_count}",
        "",
        "rows written:",
        f"  restaurants          {len(tables.restaurants):>6}",
        f"  cuisines             {len(tables.cuisines):>6}",
        f"  restaurant_cuisines  {len(tables.restaurant_cuisines):>6}",
        f"  restaurant_photos    {len(tables.restaurant_photos):>6}",
        f"  restaurant_hours     {len(tables.restaurant_hours):>6}",
    ]

    if tables.dropped_counts:
        lines.append("")
        lines.append("dropped reasons:")
        for reason, count in tables.dropped_counts.items():
            lines.append(f"  {reason:<24} {count:>4}")

    if stats is not None:
        lines.extend(
            [
                "",
                "yelp api usage:",
                f"  search calls         {stats.search_calls:>6}",
                f"  detail calls         {stats.detail_calls:>6}",
                f"  total live calls     {stats.total_calls:>6}",
                f"  search cache hits    {stats.search_cache_hits:>6}",
                f"  detail cache hits    {stats.detail_cache_hits:>6}",
                f"  budget exhausted     {str(stats.budget_exhausted):>6}",
            ]
        )

    lines.append("")
    return "\n".join(lines)


def _write_csv(
    path: Path,
    fieldnames: Sequence[str],
    rows: Sequence[Mapping[str, object]],
) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_clean_csvs(
    out_dir: Path,
    tables: CleanedTables,
    stats: FetchStats | None = None,
) -> None:
    """Write all 5 clean CSVs plus `report.txt` into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "cuisines.csv", CUISINE_FIELDS, tables.cuisines)
    _write_csv(out_dir / "restaurants.csv", RESTAURANT_FIELDS, tables.restaurants)
    _write_csv(
        out_dir / "restaurant_cuisines.csv",
        RESTAURANT_CUISINE_FIELDS,
        tables.restaurant_cuisines,
    )
    _write_csv(
        out_dir / "restaurant_photos.csv",
        RESTAURANT_PHOTO_FIELDS,
        tables.restaurant_photos,
    )
    _write_csv(
        out_dir / "restaurant_hours.csv",
        RESTAURANT_HOUR_FIELDS,
        tables.restaurant_hours,
    )
    (out_dir / "report.txt").write_text(format_report(tables, stats), encoding="utf-8")


# --------------------------------------------------------------------------
# Cached, call-budgeted Yelp API fetcher
# --------------------------------------------------------------------------


def _load_json_object(path: Path) -> dict[str, object]:
    data: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return cast("dict[str, object]", data)


def _save_json_object(path: Path, payload: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(path)


class YelpAuthError(RuntimeError):
    """Raised when Yelp rejects the API key with HTTP 401 or 403."""


class YelpFetcher:
    """Resumable Yelp Places v3 client with disk caching and a hard call cap."""

    def __init__(
        self,
        *,
        http_client: httpx.Client,
        api_key: str,
        cache_dir: Path,
        max_calls: int = 700,
        delay: float = 0.15,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.http_client = http_client
        self.api_key = api_key
        self.cache_dir = cache_dir
        self.max_calls = max_calls
        self.delay = delay
        self.sleep_fn = sleep_fn
        self.stats = FetchStats()

    def _request_json(
        self,
        path: str,
        *,
        params: Mapping[str, str | int | float] | None = None,
        is_detail: bool,
    ) -> dict[str, object] | None:
        if self.stats.total_calls >= self.max_calls:
            self.stats.budget_exhausted = True
            return None

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        url = f"{YELP_API_BASE}{path}"

        for attempt in range(4):
            if self.stats.total_calls >= self.max_calls:
                self.stats.budget_exhausted = True
                return None

            if self.stats.total_calls > 0 and self.delay > 0:
                self.sleep_fn(self.delay)

            if is_detail:
                self.stats.detail_calls += 1
            else:
                self.stats.search_calls += 1

            response = self.http_client.get(url, headers=headers, params=params, timeout=20.0)
            if response.status_code in {401, 403}:
                raise YelpAuthError(
                    f"Yelp API returned {response.status_code}; check YELP_API_KEY in .env."
                )
            if response.status_code == 404:
                return None
            if response.status_code == 429 or response.status_code >= 500:
                if attempt == 3:
                    response.raise_for_status()
                retry_after = _as_float(response.headers.get("Retry-After"))
                backoff = retry_after if retry_after is not None else float(2**attempt)
                self.sleep_fn(backoff)
                continue

            response.raise_for_status()
            payload: object = response.json()
            if not isinstance(payload, dict):
                raise ValueError(f"Unexpected non-object Yelp response for {path}")
            return cast("dict[str, object]", payload)

        return None

    def fetch_search_page(
        self,
        neighborhood: Neighborhood,
        *,
        offset: int,
        sort_by: str = "best_match",
    ) -> dict[str, object] | None:
        cache_path = self.cache_dir / "search" / f"{neighborhood.name}_{sort_by}_off{offset}.json"
        if cache_path.exists():
            self.stats.search_cache_hits += 1
            return _load_json_object(cache_path)

        payload = self._request_json(
            "/businesses/search",
            params={
                "latitude": neighborhood.lat,
                "longitude": neighborhood.lng,
                "radius": neighborhood.radius_m,
                "categories": "restaurants",
                "sort_by": sort_by,
                "limit": SEARCH_PAGE_SIZE,
                "offset": offset,
            },
            is_detail=False,
        )
        if payload is not None:
            _save_json_object(cache_path, payload)
        return payload

    def fetch_business_detail(self, yelp_id: str) -> dict[str, object] | None:
        safe_id = yelp_id.replace("/", "_")
        cache_path = self.cache_dir / "details" / f"{safe_id}.json"
        if cache_path.exists():
            self.stats.detail_cache_hits += 1
            return _load_json_object(cache_path)

        payload = self._request_json(f"/businesses/{yelp_id}", is_detail=True)
        if payload is not None:
            _save_json_object(cache_path, payload)
        return payload

    def collect_san_diego_restaurants(
        self,
        *,
        target: int = 550,
        neighborhoods: Sequence[Neighborhood] = SAN_DIEGO_NEIGHBORHOODS,
        sort_by: str = "best_match",
    ) -> list[dict[str, object]]:
        """Search across San Diego neighborhoods and fetch Details for up to `target` places."""
        candidate_ids: list[str] = []
        seen_ids: set[str] = set()
        seen_name_addr: set[tuple[str, str]] = set()

        # Round-robin page 0 across all neighborhoods first so geographic coverage
        # stays balanced even for smaller `--target` runs.
        offsets = list(range(0, YELP_MAX_SEARCH_OFFSET, SEARCH_PAGE_SIZE))
        exhausted_neighborhoods: set[str] = set()

        for offset in offsets:
            if len(candidate_ids) >= target or self.stats.budget_exhausted:
                break
            for nbhd in neighborhoods:
                if len(candidate_ids) >= target or self.stats.budget_exhausted:
                    break
                if nbhd.name in exhausted_neighborhoods:
                    continue

                page = self.fetch_search_page(nbhd, offset=offset, sort_by=sort_by)
                if page is None:
                    break

                raw_businesses = page.get("businesses")
                if not isinstance(raw_businesses, list) or not raw_businesses:
                    exhausted_neighborhoods.add(nbhd.name)
                    continue

                businesses = cast("list[object]", raw_businesses)
                for raw_biz in businesses:
                    biz = _as_mapping(raw_biz)
                    yelp_id = _as_nonempty_str(biz.get("id"))
                    if yelp_id is None or yelp_id in seen_ids:
                        continue
                    ok, _ = _is_valid_sd_candidate(biz)
                    if not ok:
                        continue
                    name = (_as_nonempty_str(biz.get("name")) or "").lower()
                    loc = _as_mapping(biz.get("location"))
                    addr = (_as_nonempty_str(loc.get("address1")) or "").lower()
                    if (name, addr) in seen_name_addr:
                        continue
                    seen_ids.add(yelp_id)
                    seen_name_addr.add((name, addr))
                    candidate_ids.append(yelp_id)
                    if len(candidate_ids) >= target:
                        break

                total = _as_int(page.get("total")) or 0
                if offset + len(businesses) >= total or len(businesses) < SEARCH_PAGE_SIZE:
                    exhausted_neighborhoods.add(nbhd.name)

        details: list[dict[str, object]] = []
        for idx, yelp_id in enumerate(candidate_ids, start=1):
            if self.stats.budget_exhausted:
                break
            detail = self.fetch_business_detail(yelp_id)
            if detail is not None:
                details.append(detail)
            if idx % 50 == 0 or idx == len(candidate_ids):
                print(
                    f"  details fetched: {len(details)}/{len(candidate_ids)} "
                    f"(live calls: {self.stats.total_calls}/{self.max_calls}, "
                    f"cache hits: {self.stats.detail_cache_hits})",
                    flush=True,
                )

        return details


def load_cached_details(cache_dir: Path) -> list[dict[str, object]]:
    """Read all previously cached Business Details JSON files from disk."""
    details_dir = cache_dir / "details"
    if not details_dir.exists():
        return []
    records: list[dict[str, object]] = []
    for path in sorted(details_dir.glob("*.json")):
        records.append(_load_json_object(path))
    return records


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "out_dir",
        type=Path,
        help="directory where the cleaned CSVs and report.txt will be written",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("data/yelp_cache"),
        help="directory for caching raw Yelp JSON responses (default: data/yelp_cache)",
    )
    parser.add_argument(
        "--target",
        type=int,
        default=550,
        help="maximum number of unique open restaurants to collect (default: 550)",
    )
    parser.add_argument(
        "--max-calls",
        type=int,
        default=700,
        help="hard ceiling on live Yelp API calls for this run (default: 700)",
    )
    parser.add_argument(
        "--sort-by",
        choices=("best_match", "rating", "review_count"),
        default="best_match",
        help="Yelp search sort order (default: best_match)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.15,
        help="seconds to pause between live Yelp API calls (default: 0.15)",
    )
    parser.add_argument(
        "--keep-source-urls",
        action="store_true",
        help="also write Yelp CDN URLs into restaurant_photos.csv `url` column",
    )
    parser.add_argument(
        "--clean-only",
        action="store_true",
        help="rebuild CSVs strictly from cached detail JSON files (0 API calls)",
    )
    args = parser.parse_args(argv)

    stats: FetchStats | None = None
    if args.clean_only:
        businesses = load_cached_details(args.cache_dir)
        if not businesses:
            print(
                f"No cached detail JSON files found in {args.cache_dir / 'details'}",
                file=sys.stderr,
            )
            return 1
        print(f"loaded {len(businesses)} cached detail records from {args.cache_dir}")
    else:
        settings = YelpSettings()
        if settings.yelp_api_key is None or not settings.yelp_api_key.get_secret_value().strip():
            print(
                "YELP_API_KEY is not set. Add YELP_API_KEY=... to apps/backend/api/.env "
                "or export it in your shell.",
                file=sys.stderr,
            )
            return 1

        api_key = settings.yelp_api_key.get_secret_value().strip()
        with httpx.Client() as http_client:
            fetcher = YelpFetcher(
                http_client=http_client,
                api_key=api_key,
                cache_dir=args.cache_dir,
                max_calls=args.max_calls,
                delay=args.delay,
            )
            try:
                businesses = fetcher.collect_san_diego_restaurants(
                    target=args.target,
                    sort_by=args.sort_by,
                )
            except YelpAuthError as exc:
                print(str(exc), file=sys.stderr)
                return 1
            stats = fetcher.stats

        if stats.budget_exhausted:
            print(
                f"Reached --max-calls ceiling ({args.max_calls}). "
                "Re-run later to resume from disk cache.",
                file=sys.stderr,
            )

    tables = clean_yelp_businesses(businesses, keep_source_urls=args.keep_source_urls)
    write_clean_csvs(args.out_dir, tables, stats=stats)
    print(format_report(tables, stats))
    print(f"wrote clean CSVs to {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
