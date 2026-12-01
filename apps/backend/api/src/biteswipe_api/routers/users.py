from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from biteswipe_api.dependencies import CurrentUser, DbSession
from biteswipe_api.models import Cuisine, User
from biteswipe_api.schemas.user import UserPreferencesUpdate, UserResponse

router = APIRouter(prefix="/api", tags=["users"])


def _load_user_with_preferences(
    session: DbSession,
    user_id: int,
    *,
    for_update: bool = False,
) -> User:
    stmt = select(User).where(User.id == user_id).options(selectinload(User.preferred_cuisines))
    if for_update:
        stmt = stmt.with_for_update()
    return session.scalars(stmt).one()


@router.get("/me", response_model=UserResponse)
def me(user: CurrentUser, session: DbSession) -> UserResponse:
    loaded = _load_user_with_preferences(session, user.id)
    return UserResponse.model_validate(loaded)


@router.put("/me/preferences", response_model=UserResponse)
def update_preferences(
    payload: UserPreferencesUpdate,
    user: CurrentUser,
    session: DbSession,
) -> UserResponse:
    """Replace all user preferences and mark onboarding complete.

    This is a full-replacement PUT: omitted fields reset to their defaults
    (`[]` / `None`), which also backs the skip-onboarding flow. Clients
    editing preferences later should send the complete preference object.
    """
    matched_cuisines: list[Cuisine] = []
    if payload.preferred_cuisines:
        matched_cuisines = list(
            session.scalars(select(Cuisine).where(Cuisine.name.in_(payload.preferred_cuisines)))
        )
        found_names = {c.name for c in matched_cuisines}
        unknown = sorted(set(payload.preferred_cuisines) - found_names)
        if unknown:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unknown cuisines: {', '.join(unknown)}",
            )

    loaded = _load_user_with_preferences(session, user.id, for_update=True)
    loaded.preferred_cuisines = matched_cuisines
    loaded.preferred_price_min = payload.preferred_price_min
    loaded.preferred_price_max = payload.preferred_price_max
    loaded.preferred_radius_mi = payload.preferred_radius_mi
    loaded.home_lat = Decimal(f"{payload.home_lat:.6f}") if payload.home_lat is not None else None
    loaded.home_lng = Decimal(f"{payload.home_lng:.6f}") if payload.home_lng is not None else None
    if loaded.onboarding_completed_at is None:
        loaded.onboarding_completed_at = dt.datetime.now(dt.UTC)

    session.commit()
    return UserResponse.model_validate(loaded)
