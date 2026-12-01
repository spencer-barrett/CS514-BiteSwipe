"""SQLAlchemy query builders for personalized restaurant feed ranking."""

from __future__ import annotations

from sqlalchemy import (
    ColumnElement,
    Float,
    Select,
    and_,
    case,
    cast,
    exists,
    func,
    literal,
    select,
    union_all,
)
from sqlalchemy.orm import selectinload

from biteswipe_api.models import (
    Restaurant,
    RestaurantCuisine,
    Swipe,
    User,
    UserPreferredCuisine,
)

# Rating scaled into [0.0, RATING_WEIGHT]. Unrated (NULL) rows map to 0.0 and
# fall behind rated rows via the `external_rating DESC NULLS LAST` tie-breaker.
RATING_MAX = 5.0
RATING_WEIGHT = 1.0

# Cuisine affinity weights: onboarding selections act as a warm-start prior,
# while swipe history uses Laplace smoothing `(likes - passes) / (total + k)`.
ONBOARDING_CUISINE_WEIGHT = 1.0
SWIPE_CUISINE_WEIGHT = 1.0
SWIPE_SMOOTHING_PRIOR = 2.0

# Soft price-range adjustments; unpriced (NULL) restaurants stay neutral (0.0).
PRICE_MATCH_BONUS = 0.5
PRICE_MISMATCH_PENALTY = 0.5

FEED_CARD_LOADERS = (
    selectinload(Restaurant.cuisines),
    selectinload(Restaurant.photos),
)


def rating_score_expr() -> ColumnElement[float]:
    """Base quality signal normalized from Google's 0..5 rating."""
    rating: ColumnElement[float] = cast(func.coalesce(Restaurant.external_rating, 0.0), Float())
    return (rating / RATING_MAX) * RATING_WEIGHT


def cuisine_score_expr(user_id: int) -> ColumnElement[float]:
    """Average cuisine affinity for a restaurant from onboarding + swipe history."""
    onboarding_signals = select(
        UserPreferredCuisine.cuisine_id.label("cuisine_id"),
        literal(ONBOARDING_CUISINE_WEIGHT, type_=Float()).label("signal"),
    ).where(UserPreferredCuisine.user_id == user_id)

    net_likes = func.sum(case((Swipe.liked.is_(True), 1.0), else_=-1.0))
    smoothed_swipe_signal = (
        cast(net_likes, Float()) / (func.count() + SWIPE_SMOOTHING_PRIOR)
    ) * SWIPE_CUISINE_WEIGHT

    swipe_signals = (
        select(
            RestaurantCuisine.cuisine_id.label("cuisine_id"),
            smoothed_swipe_signal.label("signal"),
        )
        .select_from(Swipe)
        .join(RestaurantCuisine, RestaurantCuisine.restaurant_id == Swipe.restaurant_id)
        .where(Swipe.user_id == user_id)
        .group_by(RestaurantCuisine.cuisine_id)
    )

    combined_signals = union_all(onboarding_signals, swipe_signals).cte("raw_cuisine_signals")
    cuisine_affinity = (
        select(
            combined_signals.c.cuisine_id.label("cuisine_id"),
            func.sum(combined_signals.c.signal).label("weight"),
        )
        .group_by(combined_signals.c.cuisine_id)
        .cte("cuisine_affinity")
    )

    avg_affinity = (
        select(func.avg(func.coalesce(cuisine_affinity.c.weight, 0.0)))
        .select_from(RestaurantCuisine)
        .outerjoin(
            cuisine_affinity,
            cuisine_affinity.c.cuisine_id == RestaurantCuisine.cuisine_id,
        )
        .where(RestaurantCuisine.restaurant_id == Restaurant.id)
        .scalar_subquery()
    )

    # Restaurants with no cuisine tags produce NULL from AVG(); coalesce to 0.0.
    return cast(func.coalesce(avg_affinity, 0.0), Float())


def price_score_expr(user: User) -> ColumnElement[float]:
    """Soft boost when a restaurant matches the user's preferred price range."""
    if user.preferred_price_min is None and user.preferred_price_max is None:
        return literal(0.0, type_=Float())

    bounds: list[ColumnElement[bool]] = []
    if user.preferred_price_min is not None:
        bounds.append(Restaurant.price_level >= user.preferred_price_min)
    if user.preferred_price_max is not None:
        bounds.append(Restaurant.price_level <= user.preferred_price_max)

    return cast(
        case(
            (Restaurant.price_level.is_(None), 0.0),
            (and_(*bounds), PRICE_MATCH_BONUS),
            else_=-PRICE_MISMATCH_PENALTY,
        ),
        Float(),
    )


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

    score = rating_score_expr() + cuisine_score_expr(user.id) + price_score_expr(user)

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
