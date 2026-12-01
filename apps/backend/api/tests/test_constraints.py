from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from biteswipe_api.models import (
    Restaurant,
    RestaurantCuisine,
    RestaurantHour,
    RestaurantPhoto,
    Swipe,
    User,
    UserPreferredCuisine,
)
from tests.conftest import (
    make_cuisine,
    make_hour,
    make_photo,
    make_restaurant,
    make_swipe,
    make_user,
)


def test_unique_restaurant_name_and_address_enforced(db_session: Session) -> None:
    make_restaurant(db_session, name="Starbucks", address_line1="100 Broadway")
    # Same chain name at a different address is allowed.
    make_restaurant(db_session, name="Starbucks", address_line1="200 Market St")

    with pytest.raises(IntegrityError) as exc_info:
        make_restaurant(db_session, name="Starbucks", address_line1="100 Broadway")
    assert "uq_restaurants_name_address" in str(exc_info.value)
    db_session.rollback()


def test_unique_swipe_per_user_and_restaurant_enforced(db_session: Session) -> None:
    user = make_user(db_session, firebase_uid="uid-constraint")
    restaurant = make_restaurant(db_session)
    make_swipe(db_session, user=user, restaurant=restaurant, liked=True)

    with pytest.raises(IntegrityError) as exc_info:
        make_swipe(db_session, user=user, restaurant=restaurant, liked=False)
    assert "uq_swipes_user_restaurant" in str(exc_info.value)
    db_session.rollback()


def test_unique_photo_position_per_restaurant_enforced(db_session: Session) -> None:
    restaurant = make_restaurant(db_session)
    make_photo(db_session, restaurant, position=0)

    with pytest.raises(IntegrityError) as exc_info:
        make_photo(db_session, restaurant, position=0)
    assert "uq_restaurant_photos_position" in str(exc_info.value)
    db_session.rollback()


@pytest.mark.parametrize(
    ("overrides", "constraint_name"),
    [
        ({"price_level": 0}, "ck_restaurants_price_level"),
        ({"price_level": 5}, "ck_restaurants_price_level"),
        ({"external_rating": Decimal("-0.1")}, "ck_restaurants_rating"),
        ({"external_rating": Decimal("5.1")}, "ck_restaurants_rating"),
        ({"lat": Decimal("91.000000")}, "ck_restaurants_lat"),
        ({"lng": Decimal("181.000000")}, "ck_restaurants_lng"),
    ],
)
def test_restaurant_check_constraints(
    db_session: Session,
    overrides: dict[str, object],
    constraint_name: str,
) -> None:
    with pytest.raises(IntegrityError) as exc_info:
        make_restaurant(db_session, **overrides)  # type: ignore[arg-type]
    assert constraint_name in str(exc_info.value)
    db_session.rollback()


def test_restaurant_hour_day_of_week_check_constraint(db_session: Session) -> None:
    restaurant = make_restaurant(db_session)
    with pytest.raises(IntegrityError) as exc_info:
        make_hour(db_session, restaurant, day_of_week=7)
    assert "ck_restaurant_hours_dow" in str(exc_info.value)
    db_session.rollback()


def test_deleting_restaurant_cascades_to_children(db_session: Session) -> None:
    cuisine = make_cuisine(db_session, "ramen")
    user = make_user(db_session, firebase_uid="uid-cascade")
    restaurant = make_restaurant(db_session, cuisines=[cuisine])
    make_photo(db_session, restaurant, position=0)
    make_hour(db_session, restaurant, day_of_week=1)
    make_swipe(db_session, user=user, restaurant=restaurant, liked=True)
    db_session.commit()

    restaurant_id = restaurant.id
    db_session.delete(db_session.get_one(Restaurant, restaurant_id))
    db_session.commit()

    assert (
        db_session.scalars(
            select(RestaurantPhoto).where(RestaurantPhoto.restaurant_id == restaurant_id)
        ).all()
        == []
    )
    assert (
        db_session.scalars(
            select(RestaurantHour).where(RestaurantHour.restaurant_id == restaurant_id)
        ).all()
        == []
    )
    assert (
        db_session.scalars(
            select(RestaurantCuisine).where(RestaurantCuisine.restaurant_id == restaurant_id)
        ).all()
        == []
    )
    assert db_session.scalars(select(Swipe).where(Swipe.restaurant_id == restaurant_id)).all() == []


@pytest.mark.parametrize(
    ("attrs", "constraint_name"),
    [
        ({"preferred_price_min": 0}, "ck_users_preferred_price_min"),
        ({"preferred_price_max": 5}, "ck_users_preferred_price_max"),
        ({"preferred_price_min": 3, "preferred_price_max": 2}, "ck_users_preferred_price_range"),
        ({"preferred_radius_mi": 0}, "ck_users_preferred_radius_mi"),
        ({"preferred_radius_mi": 31}, "ck_users_preferred_radius_mi"),
        ({"home_lat": Decimal("91.000000"), "home_lng": Decimal("0")}, "ck_users_home_lat"),
        ({"home_lat": Decimal("0"), "home_lng": Decimal("181.000000")}, "ck_users_home_lng"),
        ({"home_lat": Decimal("32.715700")}, "ck_users_home_coords_pair"),
        ({"home_lng": Decimal("-117.161100")}, "ck_users_home_coords_pair"),
    ],
)
def test_user_preference_check_constraints(
    db_session: Session,
    attrs: dict[str, object],
    constraint_name: str,
) -> None:
    user = User(firebase_uid="uid-ck-user", email="ck@example.com", **attrs)  # type: ignore[arg-type]
    db_session.add(user)
    with pytest.raises(IntegrityError) as exc_info:
        db_session.flush()
    assert constraint_name in str(exc_info.value)
    db_session.rollback()


def test_deleting_user_cascades_to_preferred_cuisines(db_session: Session) -> None:
    cuisine = make_cuisine(db_session, "korean")
    user = make_user(db_session, firebase_uid="uid-pref-cascade")
    user.preferred_cuisines = [cuisine]
    db_session.commit()

    user_id = user.id
    db_session.delete(db_session.get_one(User, user_id))
    db_session.commit()

    assert (
        db_session.scalars(
            select(UserPreferredCuisine).where(UserPreferredCuisine.user_id == user_id)
        ).all()
        == []
    )
