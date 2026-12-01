from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from biteswipe_api.dependencies import DbSession
from biteswipe_api.models import Cuisine, RestaurantCuisine
from biteswipe_api.schemas.cuisine import CuisineSummary

router = APIRouter(prefix="/api/cuisines", tags=["cuisines"])


@router.get("", response_model=list[CuisineSummary])
def list_cuisines(
    session: DbSession,
    min_restaurants: Annotated[
        int, Query(ge=0, description="only return cuisines with at least this many restaurants")
    ] = 0,
) -> list[CuisineSummary]:
    """All cuisines ordered by popularity (restaurant count descending)."""
    restaurant_count = func.count(RestaurantCuisine.restaurant_id).label("restaurant_count")

    stmt = (
        select(Cuisine.id, Cuisine.name, restaurant_count)
        .outerjoin(RestaurantCuisine, RestaurantCuisine.cuisine_id == Cuisine.id)
        .group_by(Cuisine.id, Cuisine.name)
        .having(restaurant_count >= min_restaurants)
        .order_by(restaurant_count.desc(), Cuisine.name.asc())
    )

    return [
        CuisineSummary(id=cid, name=name, restaurant_count=count)
        for cid, name, count in session.execute(stmt).all()
    ]
