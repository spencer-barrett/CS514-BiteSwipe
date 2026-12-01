from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class CuisineSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    restaurant_count: int
