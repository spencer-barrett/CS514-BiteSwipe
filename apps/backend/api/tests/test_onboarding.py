from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from biteswipe_api.models import User
from tests.conftest import AuthClientFactory, make_cuisine, make_restaurant


def test_list_cuisines_orders_by_popularity_and_filters_min_restaurants(
    client: httpx.Client,
    db_session: Session,
) -> None:
    mexican = make_cuisine(db_session, "mexican")
    sushi = make_cuisine(db_session, "sushi")
    make_cuisine(db_session, "unused")

    make_restaurant(db_session, name="Taco 1", address_line1="1 A St", cuisines=[mexican])
    make_restaurant(db_session, name="Taco 2", address_line1="2 A St", cuisines=[mexican])
    make_restaurant(db_session, name="Sushi 1", address_line1="3 A St", cuisines=[sushi])
    db_session.commit()

    all_res = client.get("/api/cuisines")
    assert all_res.status_code == 200
    assert [(c["name"], c["restaurant_count"]) for c in all_res.json()] == [
        ("mexican", 2),
        ("sushi", 1),
        ("unused", 0),
    ]

    filtered = client.get("/api/cuisines", params={"min_restaurants": 2})
    assert filtered.status_code == 200
    assert [(c["name"], c["restaurant_count"]) for c in filtered.json()] == [("mexican", 2)]


def test_me_defaults_to_onboarding_incomplete(
    auth_client_for: AuthClientFactory,
) -> None:
    authed = auth_client_for(uid="uid-onboard-new", email="new@example.com")
    res = authed.get("/api/me")
    assert res.status_code == 200
    body = res.json()
    assert body["onboarding_completed"] is False
    assert body["preferred_cuisines"] == []
    assert body["preferred_price_min"] is None
    assert body["preferred_price_max"] is None
    assert body["preferred_radius_mi"] is None
    assert body["home_lat"] is None
    assert body["home_lng"] is None


def test_update_preferences_requires_auth(client: httpx.Client) -> None:
    res = client.put("/api/me/preferences", json={})
    assert res.status_code == 401


def test_update_preferences_saves_replaces_and_preserves_completion_timestamp(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    make_cuisine(db_session, "mexican")
    make_cuisine(db_session, "sushi")
    make_cuisine(db_session, "thai")
    db_session.commit()

    authed = auth_client_for(uid="uid-onboard-save", email="save@example.com")

    first = authed.put(
        "/api/me/preferences",
        json={
            "preferred_cuisines": ["  Sushi ", "mexican", "MEXICAN", ""],
            "preferred_price_min": 1,
            "preferred_price_max": 2,
            "preferred_radius_mi": 5,
            "home_lat": 32.7157,
            "home_lng": -117.1611,
        },
    )
    assert first.status_code == 200
    body = first.json()
    assert body["onboarding_completed"] is True
    assert body["preferred_cuisines"] == ["mexican", "sushi"]
    assert body["preferred_price_min"] == 1
    assert body["preferred_price_max"] == 2
    assert body["preferred_radius_mi"] == 5
    assert body["home_lat"] == pytest.approx(32.7157)
    assert body["home_lng"] == pytest.approx(-117.1611)

    user_row = db_session.scalar(select(User).where(User.firebase_uid == "uid-onboard-save"))
    assert user_row is not None
    first_completed_at = user_row.onboarding_completed_at
    assert first_completed_at is not None

    # Updating preferences later replaces cuisines and clears optional fields,
    # while keeping the original onboarding_completed_at timestamp.
    second = authed.put(
        "/api/me/preferences",
        json={
            "preferred_cuisines": ["thai"],
            "preferred_price_min": None,
            "preferred_price_max": 3,
            "preferred_radius_mi": 10,
            "home_lat": None,
            "home_lng": None,
        },
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["onboarding_completed"] is True
    assert second_body["preferred_cuisines"] == ["thai"]
    assert second_body["preferred_price_min"] is None
    assert second_body["preferred_price_max"] == 3
    assert second_body["preferred_radius_mi"] == 10
    assert second_body["home_lat"] is None
    assert second_body["home_lng"] is None

    db_session.refresh(user_row)
    assert user_row.onboarding_completed_at == first_completed_at

    # GET /api/me reflects the persisted preferences.
    me_res = authed.get("/api/me")
    assert me_res.status_code == 200
    assert me_res.json() == second_body


def test_update_preferences_skip_flow(auth_client_for: AuthClientFactory) -> None:
    authed = auth_client_for(uid="uid-onboard-skip", email="skip@example.com")
    res = authed.put("/api/me/preferences", json={})
    assert res.status_code == 200
    body = res.json()
    assert body["onboarding_completed"] is True
    assert body["preferred_cuisines"] == []
    assert body["preferred_price_min"] is None
    assert body["preferred_price_max"] is None
    assert body["preferred_radius_mi"] is None
    assert body["home_lat"] is None
    assert body["home_lng"] is None


def test_update_preferences_rejects_unknown_cuisines(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    make_cuisine(db_session, "mexican")
    db_session.commit()

    authed = auth_client_for(uid="uid-onboard-bad-cuisine", email="bad@example.com")
    res = authed.put(
        "/api/me/preferences",
        json={"preferred_cuisines": ["mexican", "martian", "atlantean"]},
    )
    assert res.status_code == 422
    assert res.json()["detail"] == "Unknown cuisines: atlantean, martian"

    # Rejected update must not mark onboarding complete.
    me_res = authed.get("/api/me")
    assert me_res.status_code == 200
    assert me_res.json()["onboarding_completed"] is False


@pytest.mark.parametrize(
    "payload",
    [
        {"preferred_price_min": 0},
        {"preferred_price_max": 5},
        {"preferred_price_min": 3, "preferred_price_max": 2},
        {"preferred_radius_mi": 0},
        {"preferred_radius_mi": 31},
        {"home_lat": 32.7157},
        {"home_lng": -117.1611},
        {"home_lat": 95.0, "home_lng": -117.0},
        {"home_lat": 32.7, "home_lng": 185.0},
        {"preferred_cuisines": [f"c{i}" for i in range(101)]},
        {"preferred_cuisines": ["x" * 65]},
    ],
)
def test_update_preferences_validates_bounds_and_pairs(
    auth_client_for: AuthClientFactory,
    payload: dict[str, object],
) -> None:
    authed = auth_client_for(uid="uid-onboard-invalid", email="invalid@example.com")
    res = authed.put("/api/me/preferences", json=payload)
    assert res.status_code == 422
