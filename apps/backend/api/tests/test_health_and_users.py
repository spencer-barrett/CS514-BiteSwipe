from __future__ import annotations

from typing import Any

import httpx
import pytest
from firebase_admin import (  # pyright: ignore[reportMissingTypeStubs]
    auth as firebase_auth,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from biteswipe_api.dependencies import verify_token
from biteswipe_api.main import app
from biteswipe_api.models import User
from tests.conftest import AuthClientFactory


def test_health(client: httpx.Client) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_me_requires_bearer_token(client: httpx.Client) -> None:
    response = client.get("/api/me")
    assert response.status_code == 401
    assert response.json()["detail"] == "Missing bearer token"
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    ("exc", "expected_detail"),
    [
        (firebase_auth.ExpiredIdTokenError("expired", None), "Token expired"),
        (firebase_auth.RevokedIdTokenError("revoked"), "Token revoked"),
        (firebase_auth.InvalidIdTokenError("invalid"), "Invalid token"),
        (ValueError("malformed"), "Invalid token"),
    ],
)
def test_me_rejects_bad_firebase_tokens(
    client: httpx.Client,
    monkeypatch: pytest.MonkeyPatch,
    exc: Exception,
    expected_detail: str,
) -> None:
    def _raise(_token: str) -> dict[str, Any]:
        raise exc

    monkeypatch.setattr(firebase_auth, "verify_id_token", _raise)
    response = client.get("/api/me", headers={"Authorization": "Bearer fake-token"})
    assert response.status_code == 401
    assert response.json()["detail"] == expected_detail


def test_me_rejects_token_without_uid(client: httpx.Client) -> None:
    app.dependency_overrides[verify_token] = lambda: {"email": "nouid@example.com"}
    response = client.get("/api/me")
    assert response.status_code == 401
    assert response.json()["detail"] == "Token has no uid"


def test_me_auto_provisions_user_idempotently(
    auth_client_for: AuthClientFactory,
    db_session: Session,
) -> None:
    authed = auth_client_for(uid="uid-new-1", email="new@example.com", name="New User")

    first = authed.get("/api/me")
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["email"] == "new@example.com"
    assert first_body["display_name"] == "New User"
    assert isinstance(first_body["id"], int)

    second = authed.get("/api/me")
    assert second.status_code == 200
    assert second.json() == first_body

    user_count = db_session.scalar(
        select(func.count(User.id)).where(User.firebase_uid == "uid-new-1")
    )
    assert user_count == 1
