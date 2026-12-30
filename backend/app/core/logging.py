from __future__ import annotations

import contextvars
import logging
import logging.config
import re
import sys
from contextvars import Token


REQUEST_ID: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


def get_request_id() -> str:
    return REQUEST_ID.get()


def set_request_id(value: str) -> Token[str]:
    return REQUEST_ID.set(value)


def reset_request_id(token: Token[str]) -> None:
    REQUEST_ID.reset(token)


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = REQUEST_ID.get()
        return True


_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def normalize_request_id(value: str | None) -> str | None:
    if value and _SAFE_REQUEST_ID.match(value):
        return value
    return None


def configure_logging(level: str = "INFO") -> None:
    numeric = getattr(logging, level.upper(), logging.INFO)
    config = {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"request_id": {"()": "app.core.logging.RequestIdFilter"}},
        "formatters": {
            "default": {
                "format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s",
                "datefmt": "%Y-%m-%dT%H:%M:%S%z",
            }
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "default",
                "filters": ["request_id"],
                "stream": sys.stdout,
            }
        },
        "root": {"handlers": ["console"], "level": numeric},
        "loggers": {
            "uvicorn": {"handlers": ["console"], "level": numeric, "propagate": False},
            "uvicorn.error": {"handlers": ["console"], "level": numeric, "propagate": False},
            "uvicorn.access": {"handlers": ["console"], "level": numeric, "propagate": False},
            "httpx": {"level": "WARNING"},
            "httpcore": {"level": "WARNING"},
            "langchain_openai": {"level": "WARNING", "handlers": [], "propagate": False},
            "openai": {"level": "WARNING", "handlers": [], "propagate": False},
            "pymilvus": {"level": "WARNING", "handlers": [], "propagate": False},
            "milvus_lite": {"level": "WARNING", "handlers": [], "propagate": False},
            "milvus_lite.server_manager": {
                "level": "WARNING",
                "handlers": [],
                "propagate": False,
            },
            "faiss.loader": {"level": "WARNING", "handlers": [], "propagate": False},
            "grpc._server": {"level": "CRITICAL", "handlers": [], "propagate": False},
        },
    }
    logging.config.dictConfig(config)
