"""Download restaurant photos, optimize them to WebP, upload to Cloudflare R2, and update Postgres.

Reads `restaurant_photos` rows whose `photo_ref` is an HTTP(S) image URL (such as
Yelp CDN URLs written by `fetch_yelp.py` + `seed.py`), converts each image to a
resized WebP with EXIF orientation baked in, uploads it to Cloudflare R2 under
`restaurants/{restaurant_id}/{position}.webp`, and writes the resulting public URL
back to `restaurant_photos.url`.

Commits after every photo so interrupted runs resume cleanly without re-uploading
photos that already point to `R2_PUBLIC_BASE_URL`.

Usage (from `apps/backend/api`):
    uv run python -m biteswipe_api.scripts.upload_photos_r2 --dry-run
    uv run python -m biteswipe_api.scripts.upload_photos_r2 --limit 5
    uv run python -m biteswipe_api.scripts.upload_photos_r2 \\
        --update-csv data/clean/restaurant_photos.csv
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

import boto3  # pyright: ignore[reportMissingTypeStubs]
import httpx
from botocore.config import Config  # pyright: ignore[reportMissingTypeStubs]
from botocore.exceptions import (  # pyright: ignore[reportMissingTypeStubs]
    BotoCoreError,
    ClientError,
)
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from biteswipe_api.config import ENV_FILE
from biteswipe_api.db import SessionLocal
from biteswipe_api.models import RestaurantPhoto

CACHE_CONTROL_IMMUTABLE = "public, max-age=31536000, immutable"
DEFAULT_MAX_WIDTH = 1000
DEFAULT_WEBP_QUALITY = 82


class R2Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    r2_account_id: str
    r2_access_key_id: str
    r2_secret_access_key: SecretStr
    r2_bucket: str
    r2_public_base_url: str

    @property
    def endpoint_url(self) -> str:
        return f"https://{self.r2_account_id.strip()}.r2.cloudflarestorage.com"

    @property
    def public_base_url(self) -> str:
        return self.r2_public_base_url.strip().rstrip("/")


class ObjectStore(Protocol):
    def put_object(
        self,
        *,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str,
        CacheControl: str,
    ) -> object: ...


@dataclass
class UploadStats:
    candidates: int = 0
    uploaded: int = 0
    skipped: int = 0
    failed: int = 0
    bytes_in: int = 0
    bytes_out: int = 0


def build_object_key(restaurant_id: int, position: int) -> str:
    return f"restaurants/{restaurant_id}/{position}.webp"


def to_webp(
    raw_bytes: bytes,
    *,
    max_width: int = DEFAULT_MAX_WIDTH,
    quality: int = DEFAULT_WEBP_QUALITY,
) -> bytes:
    """Decode an image, apply EXIF orientation, resize down, and encode as WebP."""
    with Image.open(io.BytesIO(raw_bytes)) as opened:
        img = ImageOps.exif_transpose(opened)

        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            background = Image.new("RGB", rgba.size, (255, 255, 255))
            background.paste(rgba, mask=rgba.getchannel("A"))
            rgb = background
        elif img.mode != "RGB":
            rgb = img.convert("RGB")
        else:
            rgb = img

        if max_width > 0 and rgb.width > max_width:
            new_height = max(1, round(rgb.height * (max_width / rgb.width)))
            rgb = rgb.resize(  # pyright: ignore[reportUnknownMemberType]
                (max_width, new_height),
                Image.Resampling.LANCZOS,
            )

        buf = io.BytesIO()
        rgb.save(buf, format="WEBP", quality=quality, method=4)
        return buf.getvalue()


def create_r2_client(settings: R2Settings) -> ObjectStore:
    """Create a boto3 S3 client configured for Cloudflare R2."""
    raw_client = boto3.client(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        "s3",
        endpoint_url=settings.endpoint_url,
        aws_access_key_id=settings.r2_access_key_id.strip(),
        aws_secret_access_key=settings.r2_secret_access_key.get_secret_value().strip(),
        region_name="auto",
        config=Config(signature_version="s3v4"),
    )
    return cast("ObjectStore", raw_client)


def select_pending_photos(
    session: Session,
    *,
    public_base_url: str,
    limit: int | None = None,
    force: bool = False,
) -> list[RestaurantPhoto]:
    """Return `RestaurantPhoto` rows with HTTP(S) `photo_ref` that need uploading to R2."""
    prefix = f"{public_base_url.rstrip('/')}/"
    stmt = (
        select(RestaurantPhoto)
        .where(
            or_(
                RestaurantPhoto.photo_ref.startswith("https://"),
                RestaurantPhoto.photo_ref.startswith("http://"),
            )
        )
        .order_by(RestaurantPhoto.restaurant_id, RestaurantPhoto.position)
    )
    if not force:
        stmt = stmt.where(
            or_(
                RestaurantPhoto.url.is_(None),
                ~RestaurantPhoto.url.startswith(prefix),
            )
        )
    if limit is not None:
        stmt = stmt.limit(limit)

    return list(session.scalars(stmt).all())


def sync_photos_to_r2(
    session: Session,
    *,
    http_client: httpx.Client,
    store: ObjectStore,
    bucket: str,
    public_base_url: str,
    limit: int | None = None,
    force: bool = False,
    dry_run: bool = False,
    max_width: int = DEFAULT_MAX_WIDTH,
    quality: int = DEFAULT_WEBP_QUALITY,
    delay: float = 0.05,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> UploadStats:
    """Download, convert, upload, and persist R2 URLs for pending restaurant photos."""
    normalized_base = public_base_url.rstrip("/")
    photos = select_pending_photos(
        session,
        public_base_url=normalized_base,
        limit=limit,
        force=force,
    )
    stats = UploadStats(candidates=len(photos))

    if dry_run:
        stats.skipped = len(photos)
        return stats

    for idx, photo in enumerate(photos, start=1):
        if idx > 1 and delay > 0:
            sleep_fn(delay)

        key = build_object_key(photo.restaurant_id, photo.position)
        public_url = f"{normalized_base}/{key}"

        try:
            response = http_client.get(photo.photo_ref, follow_redirects=True, timeout=20.0)
            response.raise_for_status()
            raw_bytes = response.content
            webp_bytes = to_webp(raw_bytes, max_width=max_width, quality=quality)
            store.put_object(
                Bucket=bucket,
                Key=key,
                Body=webp_bytes,
                ContentType="image/webp",
                CacheControl=CACHE_CONTROL_IMMUTABLE,
            )
            photo.url = public_url
            session.commit()
        except (
            httpx.HTTPError,
            UnidentifiedImageError,
            OSError,
            BotoCoreError,
            ClientError,
            RuntimeError,
        ) as exc:
            session.rollback()
            stats.failed += 1
            print(
                f"  [FAIL] restaurant={photo.restaurant_id} pos={photo.position}: {exc}",
                file=sys.stderr,
                flush=True,
            )
            continue

        stats.uploaded += 1
        stats.bytes_in += len(raw_bytes)
        stats.bytes_out += len(webp_bytes)

        if idx % 50 == 0 or idx == stats.candidates:
            print(
                f"  uploaded {stats.uploaded}/{stats.candidates} (failed: {stats.failed})",
                flush=True,
            )

    return stats


PHOTO_CSV_FIELDS: tuple[str, ...] = ("restaurant_id", "photo_ref", "position", "url")


def export_photo_urls_to_csv(session: Session, csv_path: Path) -> int:
    """Write persisted `restaurant_photos.url` values from Postgres back into a clean CSV."""
    if not csv_path.exists():
        raise FileNotFoundError(f"missing CSV: {csv_path}")

    stmt = select(
        RestaurantPhoto.restaurant_id,
        RestaurantPhoto.position,
        RestaurantPhoto.url,
    ).where(RestaurantPhoto.url.is_not(None))
    urls_by_key: dict[tuple[int, int], str] = {
        (int(rest_id), int(pos)): str(url)
        for rest_id, pos, url in session.execute(stmt).all()
        if url is not None
    }

    updated_rows: list[dict[str, str]] = []
    populated_count = 0
    with csv_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            key = (int(row["restaurant_id"]), int(row["position"]))
            url = urls_by_key.get(key) or (row.get("url") or "").strip()
            if url:
                populated_count += 1
            updated_rows.append(
                {
                    "restaurant_id": row["restaurant_id"].strip(),
                    "photo_ref": row["photo_ref"].strip(),
                    "position": row["position"].strip(),
                    "url": url,
                }
            )

    tmp_path = csv_path.with_suffix(".csv.tmp")
    with tmp_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=PHOTO_CSV_FIELDS)
        writer.writeheader()
        for row in updated_rows:
            writer.writerow(row)
    tmp_path.replace(csv_path)
    return populated_count


def _format_mb(byte_count: int) -> str:
    return f"{byte_count / (1024 * 1024):.2f} MB"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="upload at most N pending photos (useful for smoke testing, e.g. --limit 5)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report how many photos would be uploaded without downloading or writing",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-upload photos even if their url already points to R2_PUBLIC_BASE_URL",
    )
    parser.add_argument(
        "--max-width",
        type=int,
        default=DEFAULT_MAX_WIDTH,
        help=f"maximum WebP width in pixels (default: {DEFAULT_MAX_WIDTH})",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=DEFAULT_WEBP_QUALITY,
        help=f"WebP quality 1..100 (default: {DEFAULT_WEBP_QUALITY})",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.05,
        help="seconds to pause between photo downloads (default: 0.05)",
    )
    parser.add_argument(
        "--update-csv",
        type=Path,
        default=None,
        help=(
            "write persisted R2 URLs back into restaurant_photos.csv "
            "(e.g. data/clean/restaurant_photos.csv)"
        ),
    )
    args = parser.parse_args(argv)

    try:
        settings = R2Settings()  # pyright: ignore[reportCallIssue]
    except ValidationError as exc:
        print(
            "Missing R2 configuration. Set R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, "
            "R2_SECRET_ACCESS_KEY, R2_BUCKET, and R2_PUBLIC_BASE_URL in "
            f"apps/backend/api/.env.\n{exc}",
            file=sys.stderr,
        )
        return 1

    store = create_r2_client(settings)
    with SessionLocal() as session, httpx.Client() as http_client:
        stats = sync_photos_to_r2(
            session,
            http_client=http_client,
            store=store,
            bucket=settings.r2_bucket.strip(),
            public_base_url=settings.public_base_url,
            limit=args.limit,
            force=args.force,
            dry_run=args.dry_run,
            max_width=args.max_width,
            quality=args.quality,
            delay=args.delay,
        )

        if args.dry_run:
            print(f"dry run: {stats.candidates} photo(s) pending upload to {settings.r2_bucket}")
            return 0

        if args.update_csv is not None:
            populated = export_photo_urls_to_csv(session, args.update_csv)
            print(f"updated {args.update_csv}: {populated} photo URL(s) populated")

    print(
        f"done: uploaded={stats.uploaded} failed={stats.failed} candidates={stats.candidates} "
        f"({_format_mb(stats.bytes_in)} -> {_format_mb(stats.bytes_out)})"
    )
    return 0 if stats.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
