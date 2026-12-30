from __future__ import annotations

import asyncio
import logging
from typing import Any

from langchain_openai import ChatOpenAI
from openai import APITimeoutError

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode


logger = logging.getLogger("app.ai.llm")


def build_chat_model(settings: Settings) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.chat_model,
        api_key=settings.chat_api_key.get_secret_value(),
        base_url=settings.chat_base_url,
        request_timeout=settings.chat_timeout_seconds,
        max_retries=0,
        temperature=settings.chat_temperature,
        max_tokens=settings.chat_max_tokens,
        use_responses_api=False,
    )


def map_model_exception(exc: Exception) -> AppError:
    if isinstance(exc, AppError):
        return exc
    name = type(exc).__name__
    text = str(exc).lower()
    detail = f"{name}: {exc}"
    if isinstance(exc, (APITimeoutError, asyncio.TimeoutError, TimeoutError)) or "timeout" in name.lower():
        return AppError(ErrorCode.MODEL_TIMEOUT, log_detail=detail)
    if (
        "context_length_exceeded" in text
        or "maximum context length" in text
        or "too many tokens" in text
        or "context window" in text
    ):
        return AppError(ErrorCode.CONTEXT_LIMIT_EXCEEDED, log_detail=detail)
    return AppError(ErrorCode.MODEL_CALL_FAILED, log_detail=detail)


def ai_message_text(content: Any) -> str:
    """兼容字符串内容和 OpenAI 多段内容列表。"""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return str(content or "")

