from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import FaultType, TicketPriority


class AnalysisModelOutput(BaseModel):
    """模型必须返回的结构；sources/degraded/warnings 由后端根据证据填充。"""

    model_config = ConfigDict(extra="ignore")

    fault_type: FaultType
    priority_suggestion: TicketPriority
    possible_causes: list[str] = Field(min_length=1, max_length=8)
    analysis: str = Field(min_length=1, max_length=4000)
    steps: list[str] = Field(min_length=1, max_length=12)

    @field_validator("possible_causes", "steps")
    @classmethod
    def clean_list(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if isinstance(item, str) and item.strip()]
        if not cleaned:
            raise ValueError("列表不能为空")
        return cleaned

    @field_validator("analysis")
    @classmethod
    def clean_analysis(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("分析结论不能为空")
        return cleaned


class AnalysisWarning(BaseModel):
    code: int
    message: str


class AnalysisResult(BaseModel):
    fault_type: FaultType
    priority_suggestion: TicketPriority
    possible_causes: list[str]
    analysis: str
    steps: list[str]
    sources: list[dict[str, Any]] = Field(default_factory=list)
    degraded: bool = False
    warnings: list[AnalysisWarning] = Field(default_factory=list)

