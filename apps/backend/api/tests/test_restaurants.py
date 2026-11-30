from __future__ import annotations

import datetime as dt
from decimal import Decimal

import httpx
from sqlalchemy.orm import Session

from tests.conftest import make_cuisine, make_hour, make_photo, make_restaurant


def test_list_restaurants_pagination_and_cuisine_filter(
    client: httpx.Client,
    db_session: Session,
) -> None:
    mexican = make_cuisine(db_session, "mexican")
    sushi = make_cuisine(db_session, "sushi")

    r1 = make_restaurant(
        db_session, name="Alpha Tacos", address_line1="100 A St", cuisines=[mexican]
    )
    r2 = make_restaurant(db_session, name="Beta Sushi", address_line1="200 B St", cuisines=[sushi])
    r3 = make_restaurant(
        db_session, name="Gamma Burritos", address_line1="300 C St", cuisines=[mexican]
    )
    db_session.commit()

    page = client.get("/api/restaurants", params={"limit": 2, "offset": 1})
    assert page.status_code == 200
    assert [r["id"] for r in page.json()] == [r2.id, r3.id]

    filtered = client.get("/api/restaurants", params={"cuisine": "  Mexican "})
    assert filtered.status_code == 200
    assert [r["id"] for r in filtered.json()] == [r1.id, r3.id]
    assert filtered.json()[0]["cuisines"] == ["mexican"]


def test_list_restaurants_validates_query_bounds(client: httpx.Client) -> None:
    assert client.get("/api/restaurants", params={"limit": 0}).status_code == 422
    assert client.get("/api/restaurants", params={"limit": 201}).status_code == 422
    assert client.get("/api/restaurants", params={"offset": -1}).status_code == 422


def test_nearby_orders_by_distance_and_filters_by_radius(
    client: httpx.Client,
    db_session: Session,
) -> None:
    # Origin: Downtown San Diego (32.7157, -117.1611)
    close = make_restaurant(
        db_session,
        name="Gaslamp Grill",
        address_line1="500 5th Ave",
        lat=Decimal("32.711500"),
        lng=Decimal("-117.160200"),
    )
    mid = make_restaurant(
        db_session,
        name="North Park Cafe",
        address_line1="3000 University Ave",
        lat=Decimal("32.748300"),
        lng=Decimal("-117.129600"),
    )
    # ~11 miles away in La Jolla
    far = make_restaurant(
        db_session,
        name="La Jolla Cove Bistro",
        address_line1="1000 Prospect St",
        lat=Decimal("32.847300"),
        lng=Decimal("-117.274200"),
    )
    db_session.commit()

    res = client.get(
        "/api/restaurants/nearby",
        params={"lat": 32.7157, "lng": -117.1611, "radius_mi": 5.0},
    )
    assert res.status_code == 200
    items = res.json()
    assert [r["id"] for r in items] == [close.id, mid.id]
    assert items[0]["distance_mi"] < items[1]["distance_mi"] <= 5.0
    assert far.id not in [r["id"] for r in items]


def test_nearby_validates_coordinates_and_radius(client: httpx.Client) -> None:
    assert client.get("/api/restaurants/nearby", params={"lat": 95, "lng": -117}).status_code == 422
    assert (
        client.get(
            "/api/restaurants/nearby",
            params={"lat": 32.7, "lng": -117.1, "radius_mi": 0},
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/restaurants/nearby",
            params={"lat": 32.7, "lng": -117.1, "radius_mi": 31},
        ).status_code
        == 422
    )


def test_get_restaurant_detail_includes_hours_and_drops_null_photo_urls(
    client: httpx.Client,
    db_session: Session,
) -> None:
    italian = make_cuisine(db_session, "italian")
    restaurant = make_restaurant(
        db_session,
        name="Little Italy Pasta",
        address_line1="1500 India St",
        zip_code="92101",
        phone="+16195551234",
        website="https://pasta.example.com",
        cuisines=[italian],
    )
    make_photo(
        db_session,
        restaurant,
        position=1,
        url="https://cdn.example.com/second.jpg",
    )
    make_photo(
        db_session,
        restaurant,
        position=0,
        url="https://cdn.example.com/first.jpg",
    )
    make_photo(db_session, restaurant, position=2, url=None)
    make_hour(
        db_session,
        restaurant,
        day_of_week=5,
        open_time=dt.time(17, 0),
        close_time=dt.time(0, 0),
        closes_next_day=True,
    )
    db_session.commit()

    res = client.get(f"/api/restaurants/{restaurant.id}")
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == restaurant.id
    assert body["zip"] == "92101"
    assert body["phone"] == "+16195551234"
    assert body["website"] == "https://pasta.example.com"
    assert body["cuisines"] == ["italian"]
    assert body["photo_urls"] == [
        "https://cdn.example.com/first.jpg",
        "https://cdn.example.com/second.jpg",
    ]
    assert body["hours"] == [
        {
            "day_of_week": 5,
            "open_time": "17:00:00",
            "close_time": "00:00:00",
            "closes_next_day": True,
        }
    ]


def test_get_restaurant_returns_404_when_missing(client: httpx.Client) -> None:
    res = client.get("/api/restaurants/9999999")
    assert res.status_code == 404
    assert res.json()["detail"] == "Restaurant not found"
