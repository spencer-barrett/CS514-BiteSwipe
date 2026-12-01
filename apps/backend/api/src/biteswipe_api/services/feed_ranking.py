"""SQLAlchemy query builders for personalized restaurant feed ranking."""

from __future__ import annotations

from sqlalchemy import ColumnElement, Float, Select, cast, exists, func, select
from sqlalchemy.orm import selectinload

from biteswipe_api.models import Restaurant, Swipe, User

# Rating scaled into [0.0, RATING_WEIGHT]. Unrated (NULL) rows map to 0.0 and
# fall behind rated rows via the `external_rating DESC NULLS LAST` tie-breaker.
RATING_MAX = 5.0
RATING_WEIGHT = 1.0

FEED_CARD_LOADERS = (
    selectinload(Restaurant.cuisines),
    selectinload(Restaurant.photos),
)


def rating_score_expr() -> ColumnElement[float]:
    """Base quality signal normalized from Google's 0..5 rating."""
    rating: ColumnElement[float] = cast(func.coalesce(Restaurant.external_rating, 0.0), Float())
    return (rating / RATING_MAX) * RATING_WEIGHT


def build_feed_query(
    user: User,
    *,
    limit: int,
    cuisine: str | None = None,
) -> Select[Restaurant]:
    """Build the ranked unswiped restaurant query for a user."""
    already_swiped = exists().where(
        Swipe.user_id == user.id,
        Swipe.restaurant_id == Restaurant.id,
    )

    score = rating_score_expr()

    stmt = (
        select(Restaurant)
        .options(*FEED_CARD_LOADERS)
        .where(~already_swiped)
        .order_by(
            score.desc(),
            Restaurant.external_rating.desc().nullslast(),
            Restaurant.id.asc(),
        )
        .limit(limit)
    )

    if cuisine:
        stmt = stmt.where(Restaurant.cuisines.any(name=cuisine.strip().lower()))

    return stmt
