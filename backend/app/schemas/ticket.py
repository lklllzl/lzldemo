from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import FaultType, TaskStatus, TicketPriority, TicketStatus


def _strip_non_empty(value: str, field_name: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{field_name}不能为空")
    return value


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10000)
    fault_type: FaultType
    priority: TicketPriority

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _strip_non_empty(value, "标题")

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        return _strip_non_empty(value, "故障描述")


class TicketUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=10000)
    fault_type: FaultType | None = None
    priority: TicketPriority | None = None
    assignee_id: int | None = Field(default=None, gt=0)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        return None if value is None else _strip_non_empty(value, "标题")

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return None if value is None else _strip_non_empty(value, "故障描述")

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "TicketUpdate":
        if not self.model_fields_set:
            raise ValueError("至少提供一个要修改的字段")
        for required in ("title", "description", "fault_type", "priority"):
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} 不能为 null")
        return self


class TicketStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TicketStatus
    solution: str | None = Field(default=None, max_length=15000)

    @field_validator("solution")
    @classmethod
    def normalize_solution(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class TicketStatusLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status: TicketStatus
    to_status: TicketStatus
    operator_id: int
    created_at: datetime


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_no: str
    title: str
    description: str
    fault_type: FaultType
    priority: TicketPriority
    status: TicketStatus
    creator_id: int
    assignee_id: int | None
    ai_analysis: dict[str, Any] | None
    solution: str | None
    is_deleted: bool
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TicketDetailOut(TicketOut):
    status_logs: list[TicketStatusLogOut] = []


class TicketDeleteData(BaseModel):
    id: int
    deleted: bool = True


class AnalysisTaskData(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: str
    status: TaskStatus
    ticket_id: int | None = None
    result: dict[str, Any] | None = None
    error_code: int | None = None
    error: str | None = None
    attempts: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AnalysisStartData(BaseModel):
    task_id: str
    status: TaskStatus
