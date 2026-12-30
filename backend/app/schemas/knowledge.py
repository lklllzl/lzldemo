from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import FaultType, KnowledgeSourceType, VectorStatus


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class KnowledgeTextCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    category: FaultType
    content: str = Field(min_length=1, max_length=1_000_000)
    source: str | None = Field(default=None, max_length=200)
    version: str | None = Field(default=None, max_length=20)
    author: str | None = Field(default=None, max_length=100)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("文档标题不能为空")
        return cleaned

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("文档正文不能为空")
        return value

    @field_validator("source", "version", "author")
    @classmethod
    def clean_optional(cls, value: str | None) -> str | None:
        return _clean_optional(value)


class KnowledgeDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    category: FaultType
    source_type: KnowledgeSourceType
    source_path: str | None
    source: str | None
    version: str | None
    author: str | None
    content_hash: str
    chunk_count: int
    vector_status: VectorStatus
    vector_error: str | None
    created_at: datetime
    updated_at: datetime


class KnowledgeDeleteData(BaseModel):
    id: int
    deleted: bool = True

