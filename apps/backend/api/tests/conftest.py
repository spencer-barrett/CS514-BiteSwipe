from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Generator
from decimal import Decimal
from typing import Any, cast

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from biteswipe_api.config import get_settings
from biteswipe_api.db import Base, get_session
from biteswipe_api.dependencies import verify_token
from biteswipe_api.main import app
from biteswipe_api.models import (
    Cuisine,
    Restaurant,
    RestaurantHour,
    RestaurantPhoto,
    Swipe,
    User,
)


@pytest.fixture(scope="session")
def test_engine() -> Generator[Engine]:
    """Create a dedicated engine against TEST_DATABASE_URL and initialize the schema."""
    settings = get_settings()
    test_url = settings.test_database_url
    if not test_url:
        raise RuntimeError(
            "TEST_DATABASE_URL must be set to run the test suite "
            "(never run tests against DATABASE_URL)."
        )
    if test_url == settings.database_url:
        raise RuntimeError(
            "TEST_DATABASE_URL must differ from DATABASE_URL to avoid wiping dev/prod data."
        )

    engine = create_engine(test_url, pool_pre_ping=True)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def db_session(test_engine: Engine) -> Generator[Session]:
    """Yield a session wrapped in an outer transaction that rolls back after each test.

    Using SAVEPOINTs lets application code call session.commit() and session.rollback()
    normally while keeping every test completely isolated.
    """
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> Generator[httpx.Client]:
    """Unauthenticated TestClient wired to the isolated test DB session."""
    monkeypatch.setattr("biteswipe_api.main.init_firebase", lambda: None)

    def _override_session() -> Generator[Session]:
        yield db_session

    app.dependency_overrides[get_session] = _override_session
    try:
        # Starlette's TestClient stubs reference httpx2 when only httpx is installed,
        # leaving .get()/.post() Unknown under strict pyright. Pin to httpx.Client once here.
        with TestClient(app) as test_client:
            yield cast("httpx.Client", test_client)
    finally:
        app.dependency_overrides.clear()


AuthClientFactory = Callable[..., httpx.Client]


@pytest.fixture
def auth_client_for(client: httpx.Client) -> AuthClientFactory:
    """Return a helper that authenticates `client` as a given Firebase user."""

    def _authenticate(
        uid: str = "firebase-uid-1",
        email: str = "alice@example.com",
        name: str | None = "Alice",
    ) -> httpx.Client:
        claims: dict[str, Any] = {"uid": uid, "email": email}
        if name is not None:
            claims["name"] = name
        app.dependency_overrides[verify_token] = lambda: claims
        return client

    return _authenticate


def make_cuisine(session: Session, name: str) -> Cuisine:
    cuisine = Cuisine(name=name)
    session.add(cuisine)
    session.flush()
    return cuisine


def make_restaurant(
    session: Session,
    *,
    name: str = "Taco Stand",
    address_line1: str = "123 Main St",
    city: str = "San Diego",
    state: str = "CA",
    zip_code: str | None = "92101",
    lat: Decimal = Decimal("32.715700"),
    lng: Decimal = Decimal("-117.161100"),
    price_level: int | None = 2,
    external_rating: Decimal | None = Decimal("4.5"),
    external_rating_count: int = 100,
    phone: str | None = "+16195550100",
    website: str | None = "https://example.com",
    cuisines: list[Cuisine] | None = None,
) -> Restaurant:
    restaurant = Restaurant(
        name=name,
        address_line1=address_line1,
        city=city,
        state=state,
        zip=zip_code,
        lat=lat,
        lng=lng,
        price_level=price_level,
        external_rating=external_rating,
        external_rating_count=external_rating_count,
        phone=phone,
        website=website,
    )
    if cuisines:
        restaurant.cuisines = cuisines
    session.add(restaurant)
    session.flush()
    return restaurant


def make_photo(
    session: Session,
    restaurant: Restaurant,
    *,
    position: int = 0,
    url: str | None = "https://cdn.example.com/photo.jpg",
    photo_ref: str = "places/test/photos/ref",
) -> RestaurantPhoto:
    photo = RestaurantPhoto(
        restaurant_id=restaurant.id,
        photo_ref=photo_ref,
        position=position,
        url=url,
    )
    session.add(photo)
    session.flush()
    return photo


def make_hour(
    session: Session,
    restaurant: Restaurant,
    *,
    day_of_week: int = 1,
    open_time: dt.time = dt.time(11, 0),
    close_time: dt.time = dt.time(21, 0),
    closes_next_day: bool = False,
) -> RestaurantHour:
    hour = RestaurantHour(
        restaurant_id=restaurant.id,
        day_of_week=day_of_week,
        open_time=open_time,
        close_time=close_time,
        closes_next_day=closes_next_day,
    )
    session.add(hour)
    session.flush()
    return hour


def make_user(
    session: Session,
    *,
    firebase_uid: str = "uid-seed-1",
    email: str = "seed@example.com",
    display_name: str | None = "Seed User",
) -> User:
    user = User(firebase_uid=firebase_uid, email=email, display_name=display_name)
    session.add(user)
    session.flush()
    return user


def make_swipe(
    session: Session,
    *,
    user: User,
    restaurant: Restaurant,
    liked: bool = True,
    created_at: dt.datetime | None = None,
) -> Swipe:
    swipe = Swipe(
        user_id=user.id,
        restaurant_id=restaurant.id,
        liked=liked,
    )
    if created_at is not None:
        swipe.created_at = created_at
    session.add(swipe)
    session.flush()
    return swipe
