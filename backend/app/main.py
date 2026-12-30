from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.health import router as health_router
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.db.session import build_engine


logger = logging.getLogger("app.main")


def create_app(
    settings: Settings | None = None,
    *,
    embedding_provider=None,
    vector_store=None,
    chat_model=None,
) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        cfg.upload_dir.mkdir(parents=True, exist_ok=True)
        if cfg.milvus_is_lite:
            from pathlib import Path

            Path(cfg.milvus_uri).parent.mkdir(parents=True, exist_ok=True)
        engine, session_factory = build_engine(cfg)
        app.state.engine = engine
        app.state.session_factory = session_factory
        worker_task = None
        from app.rag.embeddings import build_embedding_provider
        from app.rag.milvus import MilvusStore
        from app.ai.llm import build_chat_model

        app.state.embedding_provider = embedding_provider or build_embedding_provider(cfg)
        app.state.vector_store = vector_store or MilvusStore(cfg)
        app.state.chat_model = chat_model or build_chat_model(cfg)
        try:
            if cfg.worker_enabled:
                from app.workers.runner import start_worker

                worker_task = start_worker(app)
            logger.info("application started env=%s", cfg.app_env)
            yield
        finally:
            if worker_task is not None:
                from app.workers.runner import stop_worker

                await stop_worker(worker_task)
            pending_tasks = list(getattr(app.state, "chat_background_tasks", set()) or ())
            if pending_tasks:
                await asyncio.gather(*pending_tasks, return_exceptions=True)
            store = app.state.vector_store
            if hasattr(store, "close"):
                await store.close()
            await engine.dispose()
            logger.info("application stopped")

    app = FastAPI(
        title=cfg.app_name,
        version=__version__,
        description="IT 运维智能工单 Agent 后端：JWT/RBAC、工单、知识库 RAG、LangGraph Agent。",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.settings_snapshot = cfg.redacted_dict()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(api_router, prefix="/api")
    return app


app = create_app()
