from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, PrivateAttr, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """所有配置只从这里读取；缺少必填项时应用无法启动。"""

    _cors_list: list[str] = PrivateAttr(default_factory=list)

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["dev", "test", "prod"]
    app_name: str = "IT Ops Ticket Agent"
    log_level: str = "INFO"

    mysql_url: str
    jwt_secret: SecretStr
    jwt_expire_minutes: int = 720
    cors_origins: str = ""

    chat_base_url: str
    chat_api_key: SecretStr
    chat_model: str
    chat_timeout_seconds: float = 60.0
    chat_temperature: float = 0.2
    chat_max_tokens: int = 1600

    embedding_base_url: str
    embedding_api_key: SecretStr
    embedding_model: str
    embedding_dim: int
    embedding_timeout_seconds: float = 30.0
    embedding_batch_size: int = 32

    milvus_uri: str
    milvus_token: SecretStr | None = None
    milvus_collection: str
    milvus_index_type: Literal["HNSW", "FLAT"] = "HNSW"
    milvus_metric_type: Literal["COSINE"] = "COSINE"
    milvus_hnsw_m: int = 16
    milvus_hnsw_ef_construction: int = 200
    milvus_search_ef: int = 64

    upload_dir: Path
    max_upload_mb: int = 20

    chunk_size: int = 800
    chunk_overlap: int = 100
    rag_top_k: int = Field(default=5, ge=1, le=50)
    rag_score_threshold: float = Field(default=0.65, ge=-1.0, le=1.0)
    rag_candidate_multiplier: int = Field(default=2, ge=1, le=10)
    history_limit: int = Field(default=10, ge=2, le=100)
    tool_timeout_seconds: float = Field(default=10.0, gt=0)
    max_tool_rounds: int = Field(default=3, ge=1, le=10)
    tool_result_max_chars: int = Field(default=6000, ge=500, le=50000)

    worker_enabled: bool = True
    worker_poll_interval_seconds: float = Field(default=1.0, gt=0)
    worker_heartbeat_seconds: float = Field(default=10.0, gt=0)
    worker_stale_seconds: float = Field(default=60.0, gt=0)
    analysis_max_attempts: int = Field(default=3, ge=1, le=10)

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET 至少 32 个字符")
        return value

    @field_validator("mysql_url")
    @classmethod
    def validate_mysql_url(cls, value: str) -> str:
        if not value.startswith("mysql+aiomysql://"):
            raise ValueError("MYSQL_URL 必须使用 mysql+aiomysql:// 异步驱动")
        return value

    @field_validator("chat_base_url", "embedding_base_url")
    @classmethod
    def validate_model_base_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if not value.startswith(("http://", "https://")):
            raise ValueError("模型 Base URL 必须以 http:// 或 https:// 开头")
        return value

    @field_validator("embedding_dim", "embedding_batch_size", "max_upload_mb")
    @classmethod
    def validate_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("该配置必须大于 0")
        return value

    @field_validator("chunk_size")
    @classmethod
    def validate_chunk_size(cls, value: int) -> int:
        if not 100 <= value <= 8000:
            raise ValueError("CHUNK_SIZE 必须在 100～8000 之间")
        return value

    @model_validator(mode="after")
    def validate_cross_fields(self) -> "Settings":
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP 必须 >= 0 且小于 CHUNK_SIZE")
        if self.worker_heartbeat_seconds >= self.worker_stale_seconds:
            raise ValueError("WORKER_HEARTBEAT_SECONDS 必须小于 WORKER_STALE_SECONDS")
        self._cors_list = self._parse_origins(self.cors_origins)
        if self.app_env == "prod":
            secret = self.jwt_secret.get_secret_value()
            if "change-me" in secret.lower() or "replace-with" in secret.lower():
                raise ValueError("生产环境不能使用示例 JWT_SECRET")
        # 本地路径按 backend/ 为基准解析，避免 uvicorn 启动目录不同导致漂移
        if not self.milvus_uri.startswith(("http://", "https://", "tcp://")):
            p = Path(self.milvus_uri)
            self.milvus_uri = str((p if p.is_absolute() else BACKEND_DIR / p).resolve())
        self.upload_dir = (
            self.upload_dir if self.upload_dir.is_absolute() else (BACKEND_DIR / self.upload_dir).resolve()
        )
        return self

    @staticmethod
    def _parse_origins(raw: str) -> list[str]:
        raw = raw.strip()
        if not raw:
            return []
        if raw.startswith("["):
            parsed = json.loads(raw)
            if not isinstance(parsed, list) or not all(isinstance(i, str) for i in parsed):
                raise ValueError("CORS_ORIGINS 必须是字符串数组")
            origins = parsed
        else:
            origins = [item.strip() for item in raw.split(",") if item.strip()]
        for origin in origins:
            if origin == "*" or not origin.startswith(("http://", "https://")):
                raise ValueError("CORS_ORIGINS 只接受明确的 http(s) 来源，不允许 *")
        return origins

    @property
    def cors_origin_list(self) -> list[str]:
        return self._cors_list

    @property
    def milvus_is_lite(self) -> bool:
        return not self.milvus_uri.startswith(("http://", "https://", "tcp://"))

    def redacted_dict(self) -> dict:
        data = self.model_dump()
        for key in list(data):
            if any(token in key.lower() for token in ("secret", "password", "api_key", "mysql_url", "token")):
                data[key] = "***"
        return data


@lru_cache
def get_settings() -> Settings:
    return Settings()
