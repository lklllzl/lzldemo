from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict


T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    code: int = 0
    message: str = "success"
    data: T | None = None


def success(data: object = None, message: str = "success") -> ApiResponse:
    return ApiResponse(code=0, message=message, data=data)

