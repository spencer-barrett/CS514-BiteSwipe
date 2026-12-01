from __future__ import annotations

import datetime as dt
from decimal import Decimal

import httpx
from sqlalchemy.orm import Session

from tests.conftest import (
    AuthClientFactory,
    make_cuisine,
    make_restaurant,
    make_swipe,
    make_user,
)


def test_feed_and_swipes_require_auth(client: httpx.Client) -> None:
    assert client.get("/api/feed").status_code == 401
    assert client.get("/api/swipes").status_code == 401
    assert client.post("/api/swipes", json={"restaurant_id": 1, "liked": True}).status_code == 401


def test_feed_orders_by_rating_nulls_last_and_excludes_swiped(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    thai = make_cuisine(db_session, "thai")
    pizza = make_cuisine(db_session, "pizza")

    unrated = make_restaurant(
        db_session,
        name="Unrated Spot",
        address_line1="10 First St",
        external_rating=None,
        cuisines=[thai],
    )
    low = make_restaurant(
        db_session,
        name="Low Rated",
        address_line1="20 Second St",
        external_rating=Decimal("3.8"),
        cuisines=[thai],
    )
    high = make_restaurant(
        db_session,
        name="High Rated",
        address_line1="30 Third St",
        external_rating=Decimal("4.9"),
        cuisines=[pizza],
    )
    already_swiped = make_restaurant(
        db_session,
        name="Already Seen",
        address_line1="40 Fourth St",
        external_rating=Decimal("5.0"),
        cuisines=[thai],
    )
    db_session.commit()

    alice = auth_client_for(uid="uid-alice", email="alice@example.com")
    swipe_res = alice.post("/api/swipes", json={"restaurant_id": already_swiped.id, "liked": False})
    assert swipe_res.status_code == 200

    feed_res = alice.get("/api/feed")
    assert feed_res.status_code == 200
    assert [r["id"] for r in feed_res.json()] == [high.id, low.id, unrated.id]

    cuisine_feed = alice.get("/api/feed", params={"cuisine": "Thai"})
    assert cuisine_feed.status_code == 200
    assert [r["id"] for r in cuisine_feed.json()] == [low.id, unrated.id]

    # Another user should still see `already_swiped` at the top of their feed.
    bob = auth_client_for(uid="uid-bob", email="bob@example.com")
    bob_feed = bob.get("/api/feed")
    assert bob_feed.status_code == 200
    assert [r["id"] for r in bob_feed.json()] == [
        already_swiped.id,
        high.id,
        low.id,
        unrated.id,
    ]


def test_feed_cold_start_preserves_rating_order_across_full_range(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    unrated = make_restaurant(
        db_session, name="No Rating", address_line1="101 Cold St", external_rating=None
    )
    zero = make_restaurant(
        db_session, name="Zero Rated", address_line1="102 Cold St", external_rating=Decimal("0.0")
    )
    low = make_restaurant(
        db_session, name="Low Rated", address_line1="103 Cold St", external_rating=Decimal("2.5")
    )
    high = make_restaurant(
        db_session, name="High Rated", address_line1="104 Cold St", external_rating=Decimal("4.7")
    )
    db_session.commit()

    authed = auth_client_for(uid="uid-cold-start", email="cold@example.com")
    res = authed.get("/api/feed")
    assert res.status_code == 200
    assert [r["id"] for r in res.json()] == [high.id, low.id, zero.id, unrated.id]


def test_feed_boosts_onboarding_preferred_cuisines_and_handles_tagless(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    sushi = make_cuisine(db_session, "sushi")
    burgers = make_cuisine(db_session, "burgers")

    preferred_spot = make_restaurant(
        db_session,
        name="Solid Sushi",
        address_line1="201 Pref St",
        external_rating=Decimal("4.0"),
        cuisines=[sushi],
    )
    other_spot = make_restaurant(
        db_session,
        name="Top Burgers",
        address_line1="202 Pref St",
        external_rating=Decimal("4.9"),
        cuisines=[burgers],
    )
    tagless_spot = make_restaurant(
        db_session,
        name="Tagless Diner",
        address_line1="203 Pref St",
        external_rating=Decimal("4.5"),
        cuisines=[],
    )
    db_session.commit()

    authed = auth_client_for(uid="uid-onboard-rank", email="pref@example.com")
    pref_res = authed.put("/api/me/preferences", json={"preferred_cuisines": ["sushi"]})
    assert pref_res.status_code == 200

    res = authed.get("/api/feed")
    assert res.status_code == 200
    ids = [r["id"] for r in res.json()]
    assert ids.index(preferred_spot.id) < ids.index(other_spot.id)
    # Tagless restaurant still scores by rating without getting NULLed out.
    assert ids.index(other_spot.id) < ids.index(tagless_spot.id)


def test_feed_adapts_to_swipe_likes_and_passes(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    thai = make_cuisine(db_session, "thai")
    pizza = make_cuisine(db_session, "pizza")
    sushi = make_cuisine(db_session, "sushi")

    # Seed history restaurants for swipes.
    past_thai = [
        make_restaurant(
            db_session,
            name=f"Past Thai {i}",
            address_line1=f"{i} Thai Rd",
            cuisines=[thai],
        )
        for i in range(3)
    ]
    past_pizza = [
        make_restaurant(
            db_session,
            name=f"Past Pizza {i}",
            address_line1=f"{i} Pizza Rd",
            cuisines=[pizza],
        )
        for i in range(3)
    ]

    # Candidate restaurants with identical ratings so swipe affinity decides order.
    cand_thai = make_restaurant(
        db_session,
        name="Candidate Thai",
        address_line1="10 Cand St",
        external_rating=Decimal("4.3"),
        cuisines=[thai],
    )
    cand_sushi = make_restaurant(
        db_session,
        name="Candidate Sushi",
        address_line1="11 Cand St",
        external_rating=Decimal("4.3"),
        cuisines=[sushi],
    )
    cand_pizza = make_restaurant(
        db_session,
        name="Candidate Pizza",
        address_line1="12 Cand St",
        external_rating=Decimal("4.3"),
        cuisines=[pizza],
    )
    db_session.commit()

    authed = auth_client_for(uid="uid-swipe-adapt", email="adapt@example.com")
    for r in past_thai:
        assert (
            authed.post("/api/swipes", json={"restaurant_id": r.id, "liked": True}).status_code
            == 200
        )
    for r in past_pizza:
        assert (
            authed.post("/api/swipes", json={"restaurant_id": r.id, "liked": False}).status_code
            == 200
        )

    res = authed.get("/api/feed")
    assert res.status_code == 200
    ids = [r["id"] for r in res.json()]
    assert ids.index(cand_thai.id) < ids.index(cand_sushi.id) < ids.index(cand_pizza.id)


def test_feed_boosts_preferred_price_range_and_keeps_null_neutral(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    in_range = make_restaurant(
        db_session,
        name="Budget Tacos",
        address_line1="301 Price St",
        price_level=1,
        external_rating=Decimal("4.2"),
    )
    unpriced = make_restaurant(
        db_session,
        name="Unpriced Cafe",
        address_line1="302 Price St",
        price_level=None,
        external_rating=Decimal("4.2"),
    )
    too_pricey = make_restaurant(
        db_session,
        name="Steakhouse",
        address_line1="303 Price St",
        price_level=4,
        external_rating=Decimal("4.2"),
    )
    db_session.commit()

    authed = auth_client_for(uid="uid-price-rank", email="price@example.com")
    pref_res = authed.put(
        "/api/me/preferences",
        json={"preferred_price_min": 1, "preferred_price_max": 2},
    )
    assert pref_res.status_code == 200

    res = authed.get("/api/feed")
    assert res.status_code == 200
    ids = [r["id"] for r in res.json()]
    # Out-of-range restaurants stay in the feed (soft boost), ranked below neutral & in-range.
    assert set(ids) == {in_range.id, unpriced.id, too_pricey.id}
    assert ids.index(in_range.id) < ids.index(unpriced.id) < ids.index(too_pricey.id)


def test_feed_ranks_by_distance_from_home_and_allows_query_override(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    # Downtown San Diego: (32.7157, -117.1611)
    downtown = make_restaurant(
        db_session,
        name="Downtown Spot",
        address_line1="401 Dist St",
        lat=Decimal("32.715700"),
        lng=Decimal("-117.161100"),
        external_rating=Decimal("4.3"),
    )
    north_park = make_restaurant(
        db_session,
        name="North Park Spot",
        address_line1="402 Dist St",
        lat=Decimal("32.748300"),
        lng=Decimal("-117.129600"),
        external_rating=Decimal("4.3"),
    )
    la_jolla = make_restaurant(
        db_session,
        name="La Jolla Spot",
        address_line1="403 Dist St",
        lat=Decimal("32.847300"),
        lng=Decimal("-117.274200"),
        external_rating=Decimal("4.3"),
    )
    db_session.commit()

    authed = auth_client_for(uid="uid-dist-rank", email="dist@example.com")
    pref_res = authed.put(
        "/api/me/preferences",
        json={
            "preferred_radius_mi": 5,
            "home_lat": 32.7157,
            "home_lng": -117.1611,
        },
    )
    assert pref_res.status_code == 200

    # Ranked using saved home coordinates (including exact 0-mile match on downtown).
    home_res = authed.get("/api/feed")
    assert home_res.status_code == 200
    home_ids = [r["id"] for r in home_res.json()]
    assert set(home_ids) == {downtown.id, north_park.id, la_jolla.id}
    assert home_ids.index(downtown.id) < home_ids.index(north_park.id) < home_ids.index(la_jolla.id)

    # Explicit query params override saved home coordinates (now near La Jolla).
    override_res = authed.get("/api/feed", params={"lat": 32.8473, "lng": -117.2742})
    assert override_res.status_code == 200
    override_ids = [r["id"] for r in override_res.json()]
    assert override_ids.index(la_jolla.id) < override_ids.index(downtown.id)


def test_feed_rejects_partial_or_out_of_bounds_coordinates(
    auth_client_for: AuthClientFactory,
) -> None:
    authed = auth_client_for(uid="uid-dist-invalid", email="badcoords@example.com")
    assert authed.get("/api/feed", params={"lat": 32.7157}).status_code == 422
    assert authed.get("/api/feed", params={"lng": -117.1611}).status_code == 422
    assert authed.get("/api/feed", params={"lat": 95.0, "lng": -117.0}).status_code == 422
    assert authed.get("/api/feed", params={"lat": 32.7, "lng": 185.0}).status_code == 422


def test_create_swipe_upserts_and_returns_404_for_missing_restaurant(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    restaurant = make_restaurant(db_session, name="Burger Joint", address_line1="55 Oak St")
    db_session.commit()

    authed = auth_client_for(uid="uid-upsert", email="upsert@example.com")

    first = authed.post("/api/swipes", json={"restaurant_id": restaurant.id, "liked": False})
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["restaurant_id"] == restaurant.id
    assert first_body["liked"] is False

    # Changing a pass to a like updates the existing row in place.
    second = authed.post("/api/swipes", json={"restaurant_id": restaurant.id, "liked": True})
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["id"] == first_body["id"]
    assert second_body["liked"] is True

    # Missing restaurant triggers FK IntegrityError -> rolled back cleanly -> 404.
    missing = authed.post("/api/swipes", json={"restaurant_id": 9999999, "liked": True})
    assert missing.status_code == 404
    assert "9999999" in missing.json()["detail"]

    # Session remains usable after rollback.
    history = authed.get("/api/swipes")
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["liked"] is True


def test_list_swipes_newest_first_and_filters_by_liked_and_user(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    alice = make_user(db_session, firebase_uid="uid-history-alice", email="a@example.com")
    bob = make_user(db_session, firebase_uid="uid-history-bob", email="b@example.com")

    r_old = make_restaurant(db_session, name="Old Like", address_line1="1 Pine St")
    r_mid = make_restaurant(db_session, name="Mid Pass", address_line1="2 Pine St")
    r_new = make_restaurant(db_session, name="New Like", address_line1="3 Pine St")
    r_bob = make_restaurant(db_session, name="Bob Only", address_line1="4 Pine St")

    t0 = dt.datetime(2026, 10, 1, 12, 0, tzinfo=dt.UTC)
    make_swipe(db_session, user=alice, restaurant=r_old, liked=True, created_at=t0)
    make_swipe(
        db_session,
        user=alice,
        restaurant=r_mid,
        liked=False,
        created_at=t0 + dt.timedelta(minutes=5),
    )
    make_swipe(
        db_session,
        user=alice,
        restaurant=r_new,
        liked=True,
        created_at=t0 + dt.timedelta(minutes=10),
    )
    make_swipe(db_session, user=bob, restaurant=r_bob, liked=True, created_at=t0)
    db_session.commit()

    alice_client = auth_client_for(uid="uid-history-alice", email="a@example.com")

    all_swipes = alice_client.get("/api/swipes")
    assert all_swipes.status_code == 200
    assert [r["id"] for r in all_swipes.json()] == [r_new.id, r_mid.id, r_old.id]

    liked_only = alice_client.get("/api/swipes", params={"liked": "true"})
    assert liked_only.status_code == 200
    assert [r["id"] for r in liked_only.json()] == [r_new.id, r_old.id]
    assert all(r["liked"] is True for r in liked_only.json())

    passed_only = alice_client.get("/api/swipes", params={"liked": "false"})
    assert passed_only.status_code == 200
    assert [r["id"] for r in passed_only.json()] == [r_mid.id]
