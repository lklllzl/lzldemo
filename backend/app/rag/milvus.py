from __future__ import annotations

import asyncio
import functools
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.rag._pymilvus import load_pymilvus


logger = logging.getLogger("app.rag.milvus")
_pymilvus = load_pymilvus()
MilvusClient = _pymilvus.MilvusClient
DataType = _pymilvus.DataType


@dataclass(slots=True)
class VectorHit:
    vector_id: str
    document_id: int
    category: str
    score: float


def _milvus_quote(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


class MilvusStore:
    """MilvusClient 的异步封装；所有客户端调用串行化，兼容 milvus-lite。"""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._collection = settings.milvus_collection
        self._client = None
        self._ready = False
        self._closed = False
        self._lock = asyncio.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="milvus")

    async def _call(self, func, *args, **kwargs):
        if self._closed:
            raise AppError(ErrorCode.VECTOR_STORE_UNAVAILABLE, "向量库已关闭")
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, functools.partial(func, *args, **kwargs))

    def _create_client(self):
        kwargs = {"uri": self._settings.milvus_uri}
        token = self._settings.milvus_token
        if token is not None and not self._settings.milvus_is_lite:
            secret = token.get_secret_value()
            if secret:
                kwargs["token"] = secret
        return MilvusClient(**kwargs)

    def _initialize_sync(self):
        settings = self._settings
        client = self._create_client()
        try:
            name = self._collection
            if not client.has_collection(name):
                schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)
                schema.add_field("id", DataType.VARCHAR, max_length=64, is_primary=True)
                schema.add_field("document_id", DataType.INT64)
                schema.add_field("category", DataType.VARCHAR, max_length=50)
                schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=settings.embedding_dim)
                index_params = client.prepare_index_params()
                if settings.milvus_index_type == "HNSW":
                    index_params.add_index(
                        field_name="embedding",
                        index_type="HNSW",
                        metric_type=settings.milvus_metric_type,
                        params={
                            "M": settings.milvus_hnsw_m,
                            "efConstruction": settings.milvus_hnsw_ef_construction,
                        },
                    )
                else:
                    index_params.add_index(
                        field_name="embedding",
                        index_type="FLAT",
                        metric_type=settings.milvus_metric_type,
                        params={},
                    )
                index_params.add_index(field_name="document_id", index_type="INVERTED")
                index_params.add_index(field_name="category", index_type="INVERTED")
                client.create_collection(
                    collection_name=name,
                    schema=schema,
                    index_params=index_params,
                )
            else:
                description = client.describe_collection(name)
                fields = {item["name"]: item for item in description.get("fields", [])}
                dim = fields.get("embedding", {}).get("params", {}).get("dim")
                if int(dim or -1) != settings.embedding_dim:
                    raise AppError(
                        ErrorCode.VECTOR_STORE_UNAVAILABLE,
                        "向量集合维度与 EMBEDDING_DIM 不一致，需要重建集合",
                        log_detail=f"collection dim={dim}, configured={settings.embedding_dim}",
                    )
            client.load_collection(name)
            return client
        except Exception:
            try:
                client.close()
            except Exception:
                logger.debug("closing failed Milvus client", exc_info=True)
            raise

    async def _ensure_ready_locked(self) -> None:
        if self._ready and self._client is not None:
            return
        self._client = await self._call(self._initialize_sync)
        self._ready = True

    @staticmethod
    def _unavailable(exc: Exception) -> AppError:
        return AppError(
            ErrorCode.VECTOR_STORE_UNAVAILABLE,
            log_detail=f"{type(exc).__name__}: {exc}",
        )

    async def upsert(self, rows: list[dict]) -> None:
        if not rows:
            return
        async with self._lock:
            try:
                await self._ensure_ready_locked()
                await self._call(self._client.upsert, collection_name=self._collection, data=rows)
            except AppError:
                raise
            except Exception as exc:
                logger.warning("Milvus upsert failed: %s", type(exc).__name__)
                raise self._unavailable(exc) from exc

    async def delete_by_document_ids(self, document_ids: list[int]) -> None:
        ids = sorted({int(item) for item in document_ids})
        if not ids:
            return
        expr = f"document_id in {json.dumps(ids)}"
        async with self._lock:
            try:
                await self._ensure_ready_locked()
                await self._call(self._client.delete, collection_name=self._collection, filter=expr)
            except AppError:
                raise
            except Exception as exc:
                logger.warning("Milvus delete failed: %s", type(exc).__name__)
                raise self._unavailable(exc) from exc

    async def search(
        self, embedding: list[float], *, top_k: int, category: str | None = None
    ) -> list[VectorHit]:
        async with self._lock:
            try:
                await self._ensure_ready_locked()
                search_params = (
                    {"ef": self._settings.milvus_search_ef}
                    if self._settings.milvus_index_type == "HNSW"
                    else {}
                )
                kwargs = {
                    "collection_name": self._collection,
                    "data": [embedding],
                    "limit": top_k,
                    "output_fields": ["document_id", "category"],
                    "search_params": search_params,
                }
                if category is not None:
                    kwargs["filter"] = f"category == {_milvus_quote(category)}"
                raw = await self._call(self._client.search, **kwargs)
            except AppError:
                raise
            except Exception as exc:
                logger.warning("Milvus search failed: %s", type(exc).__name__)
                raise self._unavailable(exc) from exc
        hits: list[VectorHit] = []
        first = raw[0] if raw else []
        for item in first:
            try:
                entity = item.get("entity", {})
                hits.append(
                    VectorHit(
                        vector_id=str(item["id"]),
                        document_id=int(entity["document_id"]),
                        category=str(entity.get("category", "")),
                        score=float(item["distance"]),
                    )
                )
            except (KeyError, TypeError, ValueError):
                logger.warning("ignore malformed Milvus hit")
        return hits

    async def close(self) -> None:
        async with self._lock:
            if self._closed:
                return
            try:
                if self._client is not None:
                    await self._call(self._client.close)
            except Exception:
                logger.warning("close Milvus client failed", exc_info=True)
            finally:
                self._client = None
                self._ready = False
                self._closed = True
                self._executor.shutdown(wait=True)
        logger.info("Milvus store closed")

