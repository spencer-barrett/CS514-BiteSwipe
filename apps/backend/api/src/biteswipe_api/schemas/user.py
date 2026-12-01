from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Any, Self

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

CuisineName = Annotated[str, StringConstraints(max_length=64)]


class UserPreferencesUpdate(BaseModel):
    """Full-replacement payload for user onboarding/preference settings."""

    preferred_cuisines: list[CuisineName] = Field(default_factory=list, max_length=100)
    preferred_price_min: int | None = Field(default=None, ge=1, le=4)
    preferred_price_max: int | None = Field(default=None, ge=1, le=4)
    preferred_radius_mi: int | None = Field(default=None, ge=1, le=30)
    home_lat: float | None = Field(default=None, ge=-90, le=90)
    home_lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("preferred_cuisines")
    @classmethod
    def _normalize_cuisines(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        normalized: list[str] = []
        for raw in value:
            name = raw.strip().lower()
            if name and name not in seen:
                seen.add(name)
                normalized.append(name)
        return normalized

    @model_validator(mode="after")
    def _validate_pairs(self) -> Self:
        if (
            self.preferred_price_min is not None
            and self.preferred_price_max is not None
            and self.preferred_price_min > self.preferred_price_max
        ):
            raise ValueError("preferred_price_min must be <= preferred_price_max")
        if (self.home_lat is None) != (self.home_lng is None):
            raise ValueError("home_lat and home_lng must both be provided or both be null")
        return self


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str | None
    onboarding_completed: bool = Field(
        validation_alias=AliasChoices("onboarding_completed_at", "onboarding_completed")
    )
    preferred_cuisines: list[str]
    preferred_price_min: int | None
    preferred_price_max: int | None
    preferred_radius_mi: int | None
    home_lat: float | None
    home_lng: float | None

    @field_validator("onboarding_completed", mode="before")
    @classmethod
    def _coerce_onboarding_completed(cls, value: object) -> bool:
        if isinstance(value, bool):
            return value
        return value is not None

    @field_validator("preferred_cuisines", mode="before")
    @classmethod
    def _flatten_cuisines(cls, value: Sequence[Any]) -> list[str]:
        return sorted(getattr(item, "name", item) for item in value)
