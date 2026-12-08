"""Bentuk respons, harus sama dengan docs/api/openapi.yaml."""

from pydantic import BaseModel, ConfigDict


class MenuOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    price: int
    available: bool


class MenuList(BaseModel):
    items: list[MenuOut]
