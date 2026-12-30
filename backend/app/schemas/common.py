from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field


T = TypeVar("T")


class HealthData(BaseModel):
    status: str
    env: str
    version: str


class PageMeta(BaseModel):
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)


class PageData(BaseModel, Generic[T]):
    list: list[T]
    total: int
    page: int
    page_size: int
