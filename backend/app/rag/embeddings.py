from __future__ import annotations

import logging
import math
from typing import Protocol, Sequence

from langchain_openai import OpenAIEmbeddings

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode


logger = logging.getLogger("app.rag.embeddings")


class EmbeddingProvider(Protocol):
    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


def _validate_vectors(vectors: list[list[float]], dim: int) -> list[list[float]]:
    cleaned: list[list[float]] = []
    for vector in vectors:
        if len(vector) != dim:
            raise AppError(
                ErrorCode.EMBEDDING_FAILED,
                f"Embedding 维度不一致：期望 {dim}，实际 {len(vector)}",
                log_detail="embedding dimension mismatch",
            )
        values = [float(item) for item in vector]
        if not all(math.isfinite(item) for item in values):
            raise AppError(
                ErrorCode.EMBEDDING_FAILED,
                "Embedding 返回了非法数值",
                log_detail="embedding contains NaN/Inf",
            )
        cleaned.append(values)
    return cleaned


class OpenAIEmbeddingProvider:
    def __init__(self, settings: Settings) -> None:
        self._dim = settings.embedding_dim
        self._batch_size = settings.embedding_batch_size
        self._embedder = OpenAIEmbeddings(
            model=settings.embedding_model,
            api_key=settings.embedding_api_key.get_secret_value(),
            base_url=settings.embedding_base_url,
            request_timeout=settings.embedding_timeout_seconds,
            max_retries=0,
            check_embedding_ctx_length=False,
            chunk_size=settings.embedding_batch_size,
            show_progress_bar=False,
        )

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        result: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = list(texts[start : start + self._batch_size])
            try:
                vectors = await self._embedder.aembed_documents(batch)
            except AppError:
                raise
            except Exception as exc:
                logger.warning("embedding documents failed: %s", type(exc).__name__)
                raise AppError(
                    ErrorCode.EMBEDDING_FAILED,
                    log_detail=f"{type(exc).__name__}: {exc}",
                ) from exc
            result.extend(_validate_vectors(vectors, self._dim))
        return result

    async def embed_query(self, text: str) -> list[float]:
        try:
            vector = await self._embedder.aembed_query(text)
        except AppError:
            raise
        except Exception as exc:
            logger.warning("embedding query failed: %s", type(exc).__name__)
            raise AppError(
                ErrorCode.EMBEDDING_FAILED,
                log_detail=f"{type(exc).__name__}: {exc}",
            ) from exc
        return _validate_vectors([vector], self._dim)[0]


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    return OpenAIEmbeddingProvider(settings)

