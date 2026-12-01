from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import httpx
import pytest
from PIL import Image
from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from biteswipe_api.models import (
    Cuisine,
    Restaurant,
    RestaurantCuisine,
    RestaurantHour,
    RestaurantPhoto,
)
from biteswipe_api.scripts.fetch_yelp import (
    Neighborhood,
    YelpAuthError,
    YelpFetcher,
    clean_yelp_businesses,
    clean_yelp_url,
    extract_cuisines,
    extract_photo_urls,
    load_cached_details,
    parse_yelp_hours,
    parse_yelp_price,
    parse_yelp_time,
    write_clean_csvs,
)
from biteswipe_api.scripts.seed import (
    build_cuisines,
    build_hours,
    build_links,
    build_photos,
    build_restaurants,
)
from biteswipe_api.scripts.upload_photos_r2 import (
    CACHE_CONTROL_IMMUTABLE,
    export_photo_urls_to_csv,
    sync_photos_to_r2,
    to_webp,
)
from tests.conftest import make_photo, make_restaurant


def _sample_yelp_detail(
    *,
    yelp_id: str = "taco-stand-san-diego",
    name: str = "The Taco Stand",
    address1: str = "645 B St",
    city: str = "San Diego",
    state: str = "CA",
    zip_code: str = "92101",
    lat: float = 32.7176,
    lng: float = -117.1585,
    is_closed: bool = False,
    price: str | None = "$",
    rating: float = 4.6,
    review_count: int = 1850,
    photos: list[str] | None = None,
) -> dict[str, object]:
    return {
        "id": yelp_id,
        "name": name,
        "is_closed": is_closed,
        "url": f"https://www.yelp.com/biz/{yelp_id}?adjust_creative=abc&utm_campaign=yelp_api_v3",
        "phone": "+16195550199",
        "rating": rating,
        "review_count": review_count,
        "price": price,
        "categories": [
            {"alias": "tacos", "title": "Tacos"},
            {"alias": "mexican", "title": "Mexican"},
            {"alias": "restaurants", "title": "Restaurants"},
        ],
        "coordinates": {"latitude": lat, "longitude": lng},
        "location": {
            "address1": address1,
            "city": city,
            "state": state,
            "zip_code": zip_code,
        },
        "image_url": "https://s3-media0.fl.yelpcdn.com/bphoto/fallback/o.jpg",
        "photos": (
            photos
            if photos is not None
            else [
                "https://s3-media0.fl.yelpcdn.com/bphoto/one/o.jpg",
                "https://s3-media0.fl.yelpcdn.com/bphoto/two/o.jpg",
                "https://s3-media0.fl.yelpcdn.com/bphoto/three/o.jpg",
            ]
        ),
        "hours": [
            {
                "hours_type": "REGULAR",
                "open": [
                    # Yelp day 0 = Monday -> DB day 1
                    {"is_overnight": False, "start": "1100", "end": "2100", "day": 0},
                    # Yelp day 5 = Saturday -> DB day 6 (overnight past midnight)
                    {"is_overnight": True, "start": "1100", "end": "0100", "day": 5},
                    # Yelp day 6 = Sunday -> DB day 0
                    {"is_overnight": False, "start": "1030", "end": "2000", "day": 6},
                ],
            }
        ],
    }


def _make_jpeg_bytes(
    width: int = 1200,
    height: int = 600,
    *,
    exif_orientation: int | None = None,
) -> bytes:
    img = Image.new("RGB", (width, height), color=(210, 90, 45))
    buf = io.BytesIO()
    if exif_orientation is not None:
        exif = img.getexif()
        exif[274] = exif_orientation  # Orientation EXIF tag
        img.save(buf, format="JPEG", exif=exif)
    else:
        img.save(buf, format="JPEG")
    return buf.getvalue()


def _make_rgba_png_bytes(width: int = 400, height: int = 300) -> bytes:
    img = Image.new("RGBA", (width, height), color=(30, 140, 200, 128))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class FakeObjectStore:
    def __init__(self, *, fail_keys: set[str] | None = None) -> None:
        self.uploads: dict[str, dict[str, Any]] = {}
        self.fail_keys = fail_keys or set()

    def put_object(
        self,
        *,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str,
        CacheControl: str,
    ) -> object:
        if Key in self.fail_keys:
            raise RuntimeError(f"simulated upload error for {Key}")
        self.uploads[Key] = {
            "bucket": Bucket,
            "body": Body,
            "content_type": ContentType,
            "cache_control": CacheControl,
        }
        return {"ETag": "fake"}


# --------------------------------------------------------------------------
# Yelp parsing helpers
# --------------------------------------------------------------------------


def test_parse_yelp_price_and_time() -> None:
    assert parse_yelp_price("$") == 1
    assert parse_yelp_price("$$") == 2
    assert parse_yelp_price("$$$") == 3
    assert parse_yelp_price("$$$$") == 4
    assert parse_yelp_price("$$$$$") is None
    assert parse_yelp_price("") is None
    assert parse_yelp_price(None) is None

    assert parse_yelp_time("0930") == ("09:30:00", False)
    assert parse_yelp_time("0000") == ("00:00:00", False)
    assert parse_yelp_time("2400") == ("00:00:00", True)
    assert parse_yelp_time("2500") is None
    assert parse_yelp_time("9:30") is None


def test_parse_yelp_hours_maps_days_and_overnight() -> None:
    hours = parse_yelp_hours(
        [
            {
                "hours_type": "DELIVERY",
                "open": [{"is_overnight": False, "start": "0900", "end": "1700", "day": 0}],
            },
            {
                "hours_type": "REGULAR",
                "open": [
                    {"is_overnight": False, "start": "1100", "end": "2100", "day": 0},  # Mon -> 1
                    {"is_overnight": False, "start": "1100", "end": "2100", "day": 0},  # dup
                    {"is_overnight": True, "start": "1700", "end": "0200", "day": 5},  # Sat -> 6
                    {"is_overnight": False, "start": "1000", "end": "2400", "day": 6},  # Sun -> 0
                ],
            },
        ]
    )
    assert hours == [
        {
            "day_of_week": 0,
            "open_time": "10:00:00",
            "close_time": "00:00:00",
            "closes_next_day": True,
        },
        {
            "day_of_week": 1,
            "open_time": "11:00:00",
            "close_time": "21:00:00",
            "closes_next_day": False,
        },
        {
            "day_of_week": 6,
            "open_time": "17:00:00",
            "close_time": "02:00:00",
            "closes_next_day": True,
        },
    ]


def test_extract_cuisines_photos_and_clean_url() -> None:
    cuisines = extract_cuisines(
        [
            {"title": "Ramen"},
            {"title": "Japanese"},
            {"title": "ramen"},
            {"title": "Restaurants"},
        ]
    )
    assert cuisines == ["ramen", "japanese"]

    photos = extract_photo_urls(
        {
            "photos": [
                "https://img.example.com/1.jpg",
                "not-a-url",
                "https://img.example.com/1.jpg",
                "https://img.example.com/2.jpg",
                "https://img.example.com/3.jpg",
                "https://img.example.com/4.jpg",
            ],
            "image_url": "https://img.example.com/fallback.jpg",
        },
        max_photos=3,
    )
    assert photos == [
        "https://img.example.com/1.jpg",
        "https://img.example.com/2.jpg",
        "https://img.example.com/3.jpg",
    ]

    fallback_only = extract_photo_urls(
        {"photos": [], "image_url": "https://img.example.com/fallback.jpg"}
    )
    assert fallback_only == ["https://img.example.com/fallback.jpg"]

    assert (
        clean_yelp_url("https://www.yelp.com/biz/taco-stand?adjust_creative=xyz&utm_medium=api")
        == "https://www.yelp.com/biz/taco-stand"
    )
    assert clean_yelp_url("javascript:alert(1)") is None


# --------------------------------------------------------------------------
# Cleaning + CSV output + seed.py integration
# --------------------------------------------------------------------------


def test_clean_yelp_businesses_filters_and_seeds_into_postgres(
    tmp_path: Path, db_session: Session
) -> None:
    records = [
        _sample_yelp_detail(yelp_id="valid-1", name="The Taco Stand", address1="645 B St"),
        # Case-insensitive duplicate of (name, address_line1) must be dropped
        _sample_yelp_detail(yelp_id="dup-1", name="the taco stand", address1="645 b st"),
        # Permanently closed must be dropped
        _sample_yelp_detail(
            yelp_id="closed-1", name="Old Diner", address1="100 A St", is_closed=True
        ),
        # Outside San Diego lat/lng bounds must be dropped
        _sample_yelp_detail(
            yelp_id="la-1",
            name="LA Spot",
            address1="200 Sunset Blvd",
            lat=34.0522,
            lng=-118.2437,
        ),
        # Second valid restaurant
        _sample_yelp_detail(
            yelp_id="valid-2",
            name="Menya Ultra",
            address1="8199 Clairemont Mesa Blvd",
            zip_code="92111-123456",
            price="$$",
            photos=["https://s3-media0.fl.yelpcdn.com/bphoto/ramen/o.jpg"],
        ),
    ]

    tables = clean_yelp_businesses(records, keep_source_urls=False)
    assert tables.read_count == 5
    assert tables.kept_count == 2
    assert tables.dropped_counts == {
        "closed": 1,
        "coords_out_of_sd_bounds": 1,
        "duplicate_name_address": 1,
    }

    write_clean_csvs(tmp_path, tables)
    assert (tmp_path / "report.txt").exists()

    # Load generated CSVs with seed.py row builders and insert into real Postgres.
    cuisines = build_cuisines(tmp_path)
    restaurants = build_restaurants(tmp_path)
    links = build_links(tmp_path)
    photos = build_photos(tmp_path)
    hours = build_hours(tmp_path)

    assert len(restaurants) == 2
    assert all(p["url"] is None for p in photos)

    db_session.execute(insert(Cuisine), cuisines)
    db_session.execute(insert(Restaurant), restaurants)
    db_session.execute(insert(RestaurantCuisine), links)
    db_session.execute(insert(RestaurantPhoto), photos)
    db_session.execute(insert(RestaurantHour), hours)
    db_session.flush()

    seeded = db_session.scalars(select(Restaurant).order_by(Restaurant.id)).all()
    assert [r.name for r in seeded] == ["Menya Ultra", "The Taco Stand"]
    assert seeded[0].zip == "92111-1234"  # truncated to 10 chars
    assert seeded[0].website == "https://www.yelp.com/biz/valid-2"


def test_seed_build_photos_backwards_compatible_without_url_column(tmp_path: Path) -> None:
    (tmp_path / "restaurant_photos.csv").write_text(
        "restaurant_id,photo_ref,position\n1,places/abc/photos/1,0\n",
        encoding="utf-8",
    )
    rows = build_photos(tmp_path)
    assert rows == [
        {
            "restaurant_id": 1,
            "photo_ref": "places/abc/photos/1",
            "position": 0,
            "url": None,
        }
    ]

    # And with a populated url column (e.g. --keep-source-urls)
    (tmp_path / "restaurant_photos.csv").write_text(
        "restaurant_id,photo_ref,position,url\n"
        "1,https://cdn.example.com/a.jpg,0,https://r2.example.com/1/0.webp\n",
        encoding="utf-8",
    )
    rows_with_url = build_photos(tmp_path)
    assert rows_with_url[0]["url"] == "https://r2.example.com/1/0.webp"


# --------------------------------------------------------------------------
# Resumable, call-capped YelpFetcher
# --------------------------------------------------------------------------


def test_yelp_fetcher_caches_skips_closed_and_caps_calls(tmp_path: Path) -> None:
    request_log: list[str] = []

    open_biz = _sample_yelp_detail(yelp_id="open-1", name="Open Spot", address1="100 Main St")
    closed_biz = _sample_yelp_detail(
        yelp_id="closed-1", name="Closed Spot", address1="200 Main St", is_closed=True
    )

    def handler(request: httpx.Request) -> httpx.Response:
        request_log.append(request.url.path)
        if request.url.path == "/v3/businesses/search":
            return httpx.Response(
                200,
                json={"businesses": [open_biz, closed_biz], "total": 2},
            )
        if request.url.path == "/v3/businesses/open-1":
            return httpx.Response(200, json=open_biz)
        return httpx.Response(404, json={"error": "not found"})

    transport = httpx.MockTransport(handler)
    nbhds = (Neighborhood("downtown", 32.7157, -117.1611, 3500),)

    # First run: 1 search call + 1 detail call (closed-1 skipped before detail call).
    with httpx.Client(transport=transport) as client:
        fetcher = YelpFetcher(
            http_client=client,
            api_key="test-key",
            cache_dir=tmp_path,
            max_calls=10,
            delay=0.0,
        )
        details = fetcher.collect_san_diego_restaurants(target=5, neighborhoods=nbhds)

    assert len(details) == 1
    assert details[0]["id"] == "open-1"
    assert request_log == ["/v3/businesses/search", "/v3/businesses/open-1"]
    assert fetcher.stats.search_calls == 1
    assert fetcher.stats.detail_calls == 1
    assert fetcher.stats.total_calls == 2

    # Second run against same cache: 0 live calls!
    request_log.clear()
    with httpx.Client(transport=transport) as client:
        fetcher2 = YelpFetcher(
            http_client=client,
            api_key="test-key",
            cache_dir=tmp_path,
            max_calls=10,
            delay=0.0,
        )
        details2 = fetcher2.collect_san_diego_restaurants(target=5, neighborhoods=nbhds)

    assert len(details2) == 1
    assert request_log == []
    assert fetcher2.stats.total_calls == 0
    assert fetcher2.stats.search_cache_hits == 1
    assert fetcher2.stats.detail_cache_hits == 1
    assert len(load_cached_details(tmp_path)) == 1


def test_yelp_fetcher_enforces_max_calls_and_auth_error(tmp_path: Path) -> None:
    biz = _sample_yelp_detail(yelp_id="open-1")

    def budget_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/businesses/search":
            return httpx.Response(200, json={"businesses": [biz], "total": 1})
        return httpx.Response(200, json=biz)

    with httpx.Client(transport=httpx.MockTransport(budget_handler)) as client:
        fetcher = YelpFetcher(
            http_client=client,
            api_key="test-key",
            cache_dir=tmp_path / "budget",
            max_calls=1,  # Only enough for the search call; detail call must not run.
            delay=0.0,
        )
        details = fetcher.collect_san_diego_restaurants(
            target=5,
            neighborhoods=(Neighborhood("downtown", 32.7157, -117.1611, 3500),),
        )

    assert details == []
    assert fetcher.stats.total_calls == 1
    assert fetcher.stats.budget_exhausted is True

    def auth_fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"code": "UNAUTHORIZED"}})

    with (
        httpx.Client(transport=httpx.MockTransport(auth_fail_handler)) as client,
        pytest.raises(YelpAuthError),
    ):
        fetcher = YelpFetcher(
            http_client=client,
            api_key="bad-key",
            cache_dir=tmp_path / "auth",
            max_calls=5,
            delay=0.0,
        )
        fetcher.collect_san_diego_restaurants(
            target=5,
            neighborhoods=(Neighborhood("downtown", 32.7157, -117.1611, 3500),),
        )


# --------------------------------------------------------------------------
# WebP image processing & R2 photo uploader
# --------------------------------------------------------------------------


def test_to_webp_resizes_transposes_exif_and_handles_rgba() -> None:
    # Wide landscape JPEG -> resized down to max_width=800
    webp_wide = to_webp(_make_jpeg_bytes(1600, 800), max_width=800, quality=80)
    with Image.open(io.BytesIO(webp_wide)) as img:
        assert img.format == "WEBP"
        assert img.size == (800, 400)

    # Portrait phone photo stored sideways (400x200 + EXIF orientation 6 -> 200x400 upright)
    webp_portrait = to_webp(
        _make_jpeg_bytes(400, 200, exif_orientation=6),
        max_width=1000,
        quality=80,
    )
    with Image.open(io.BytesIO(webp_portrait)) as img:
        assert img.format == "WEBP"
        assert img.size == (200, 400)

    # Transparent PNG -> RGB WebP without errors
    webp_alpha = to_webp(_make_rgba_png_bytes(300, 200), max_width=1000, quality=80)
    with Image.open(io.BytesIO(webp_alpha)) as img:
        assert img.format == "WEBP"
        assert img.size == (300, 200)


def test_sync_photos_to_r2_uploads_is_idempotent_and_isolates_failures(
    db_session: Session,
) -> None:
    restaurant = make_restaurant(db_session, name="R2 Ramen", address_line1="500 Convoy St")
    photo_ok = make_photo(
        db_session,
        restaurant,
        position=0,
        photo_ref="https://s3-media0.fl.yelpcdn.com/bphoto/ok/o.jpg",
        url=None,
    )
    photo_404 = make_photo(
        db_session,
        restaurant,
        position=1,
        photo_ref="https://s3-media0.fl.yelpcdn.com/bphoto/missing/o.jpg",
        url=None,
    )
    # Non-HTTP legacy photo_ref should be ignored by R2 sync.
    photo_legacy = make_photo(
        db_session,
        restaurant,
        position=2,
        photo_ref="places/legacy/photos/abc",
        url=None,
    )
    db_session.commit()

    jpeg_bytes = _make_jpeg_bytes(1200, 900)
    public_base = "https://photos.biteswipe.app"

    def img_handler(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/ok/o.jpg"):
            return httpx.Response(200, content=jpeg_bytes)
        return httpx.Response(404)

    store = FakeObjectStore()

    # Dry run must not upload or mutate DB.
    with httpx.Client(transport=httpx.MockTransport(img_handler)) as http_client:
        dry_stats = sync_photos_to_r2(
            db_session,
            http_client=http_client,
            store=store,
            bucket="biteswipe-photos",
            public_base_url=public_base,
            dry_run=True,
            delay=0.0,
        )
    assert dry_stats.candidates == 2
    assert dry_stats.skipped == 2
    assert dry_stats.uploaded == 0
    assert store.uploads == {}

    # Real run: photo_ok succeeds, photo_404 fails cleanly without rolling back photo_ok.
    with httpx.Client(transport=httpx.MockTransport(img_handler)) as http_client:
        stats = sync_photos_to_r2(
            db_session,
            http_client=http_client,
            store=store,
            bucket="biteswipe-photos",
            public_base_url=public_base,
            delay=0.0,
        )

    assert stats.candidates == 2
    assert stats.uploaded == 1
    assert stats.failed == 1
    assert stats.bytes_in == len(jpeg_bytes)
    assert stats.bytes_out > 0

    expected_key = f"restaurants/{restaurant.id}/0.webp"
    assert list(store.uploads.keys()) == [expected_key]
    assert store.uploads[expected_key]["bucket"] == "biteswipe-photos"
    assert store.uploads[expected_key]["content_type"] == "image/webp"
    assert store.uploads[expected_key]["cache_control"] == CACHE_CONTROL_IMMUTABLE

    db_session.refresh(photo_ok)
    db_session.refresh(photo_404)
    db_session.refresh(photo_legacy)
    assert photo_ok.url == f"{public_base}/{expected_key}"
    assert photo_404.url is None
    assert photo_legacy.url is None

    # Second run skips photo_ok (already on R2) and only retries photo_404.
    with httpx.Client(transport=httpx.MockTransport(img_handler)) as http_client:
        retry_stats = sync_photos_to_r2(
            db_session,
            http_client=http_client,
            store=store,
            bucket="biteswipe-photos",
            public_base_url=public_base,
            dry_run=True,
            delay=0.0,
        )
    assert retry_stats.candidates == 1

    # Force run includes both HTTP photos again.
    with httpx.Client(transport=httpx.MockTransport(img_handler)) as http_client:
        force_stats = sync_photos_to_r2(
            db_session,
            http_client=http_client,
            store=store,
            bucket="biteswipe-photos",
            public_base_url=public_base,
            force=True,
            dry_run=True,
            delay=0.0,
        )
    assert force_stats.candidates == 2


def test_export_photo_urls_to_csv_updates_csv_for_seeding(
    tmp_path: Path, db_session: Session
) -> None:
    restaurant = make_restaurant(db_session, name="CSV Sushi", address_line1="777 India St")
    make_photo(
        db_session,
        restaurant,
        position=0,
        photo_ref="https://s3-media0.fl.yelpcdn.com/bphoto/a/o.jpg",
        url=f"https://photos.biteswipe.app/restaurants/{restaurant.id}/0.webp",
    )
    make_photo(
        db_session,
        restaurant,
        position=1,
        photo_ref="https://s3-media0.fl.yelpcdn.com/bphoto/b/o.jpg",
        url=None,
    )
    db_session.commit()

    csv_path = tmp_path / "restaurant_photos.csv"
    csv_path.write_text(
        "restaurant_id,photo_ref,position,url\n"
        f"{restaurant.id},https://s3-media0.fl.yelpcdn.com/bphoto/a/o.jpg,0,\n"
        f"{restaurant.id},https://s3-media0.fl.yelpcdn.com/bphoto/b/o.jpg,1,\n",
        encoding="utf-8",
    )

    populated = export_photo_urls_to_csv(db_session, csv_path)
    assert populated == 1

    reloaded = build_photos(tmp_path)
    assert reloaded == [
        {
            "restaurant_id": restaurant.id,
            "photo_ref": "https://s3-media0.fl.yelpcdn.com/bphoto/a/o.jpg",
            "position": 0,
            "url": f"https://photos.biteswipe.app/restaurants/{restaurant.id}/0.webp",
        },
        {
            "restaurant_id": restaurant.id,
            "photo_ref": "https://s3-media0.fl.yelpcdn.com/bphoto/b/o.jpg",
            "position": 1,
            "url": None,
        },
    ]
