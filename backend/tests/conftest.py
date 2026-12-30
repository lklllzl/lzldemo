from __future__ import annotations

import hashlib
import math
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

from app.core.config import BACKEND_DIR, Settings, get_settings
from app.core.security import hash_password
from app.main import create_app
from tests.helpers import ADMIN_PASSWORD, ADMIN_USERNAME


TEST_JWT_SECRET = "test-only-jwt-secret-0123456789abcdef0123456789abcdef"


def _test_db_url() -> str:
    configured = os.environ.get("TEST_MYSQL_URL")
    if configured:
        return configured
    base = make_url(get_settings().mysql_url)
    return base.set(database=f"{base.database}_test").render_as_string(hide_password=False)


TEST_MYSQL_URL = _test_db_url()


@pytest.fixture(scope="session")
def test_db_url() -> str:
    return TEST_MYSQL_URL


@pytest.fixture(scope="session", autouse=True)
def migrate_test_database(test_db_url: str) -> None:
    env = os.environ.copy()
    env["MYSQL_URL"] = test_db_url
    env["APP_ENV"] = "test"
    env["PYTHONPATH"] = str(BACKEND_DIR)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.exit(
            "测试数据库迁移失败，请确认 TEST_MYSQL_URL 可连接且数据库已创建:\n"
            + result.stdout
            + "\n"
            + result.stderr,
            returncode=1,
        )


@pytest.fixture(scope="session")
def sync_engine() -> Iterator[Engine]:
    sync_url = make_url(TEST_MYSQL_URL).set(drivername="mysql+pymysql")
    engine = create_engine(sync_url, pool_pre_ping=True, future=True)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def admin_password_hash() -> str:
    return hash_password(ADMIN_PASSWORD)


_TABLES_TO_CLEAR = [
    "messages",
    "conversations",
    "analysis_tasks",
    "ticket_status_logs",
    "tickets",
    "knowledge_chunks",
    "knowledge_documents",
    "revoked_tokens",
    "user_roles",
    "users",
]


@pytest.fixture(autouse=True)
def clean_database(
    migrate_test_database,
    sync_engine: Engine,
    admin_password_hash: str,
) -> None:
    with sync_engine.begin() as connection:
        for table in _TABLES_TO_CLEAR:
            connection.execute(text(f"DELETE FROM {table}"))
        role_id = connection.execute(
            text("SELECT id FROM roles WHERE code = 'admin'")
        ).scalar_one()
        result = connection.execute(
            text(
                "INSERT INTO users (username, password_hash, status) "
                "VALUES (:username, :password_hash, 1)"
            ),
            {"username": ADMIN_USERNAME, "password_hash": admin_password_hash},
        )
        connection.execute(
            text("INSERT INTO user_roles (user_id, role_id) VALUES (:user_id, :role_id)"),
            {"user_id": result.lastrowid, "role_id": role_id},
        )


class FakeEmbeddingProvider:
    def __init__(self, dim: int = 32) -> None:
        self.dim = dim

    def vector(self, text: str) -> list[float]:
        values = [0.0] * self.dim
        for index in range(max(0, len(text) - 1)):
            digest = hashlib.md5(text[index : index + 2].encode("utf-8")).hexdigest()
            values[int(digest, 16) % self.dim] += 1.0
        norm = math.sqrt(sum(value * value for value in values)) or 1.0
        return [value / norm for value in values]

    async def embed_documents(self, texts):
        return [self.vector(text) for text in texts]

    async def embed_query(self, text: str):
        return self.vector(text)


class FakeBoundPlanner:
    def __init__(self, owner: "FakeChatModel") -> None:
        self.owner = owner

    async def ainvoke(self, messages):
        self.owner.planner_calls += 1
        if any(isinstance(message, ToolMessage) for message in messages):
            return AIMessage(content="", tool_calls=[])
        human = next((m for m in reversed(messages) if m.type == "human"), None)
        text = str(human.content) if human else ""
        if "查询工单" in text:
            ticket_id = int(text.split("查询工单", 1)[1].strip().split()[0])
            return self.owner._tool_call(
                "query_ticket", {"ticket_id": ticket_id}, "query_ticket"
            )
        if "历史 " in text:
            keyword = text.split("历史 ", 1)[1].strip()[:200]
            return self.owner._tool_call(
                "search_history_tickets", {"keyword": keyword}, "history"
            )
        if "知识 " in text:
            query = text.split("知识 ", 1)[1].strip()[:500]
            return self.owner._tool_call(
                "search_knowledge", {"query": query}, "knowledge"
            )
        if "VPN" in text or "排查" in text:
            query = text[:500]
            return self.owner._tool_call(
                "search_knowledge", {"query": query}, "knowledge"
            )
        return AIMessage(content="", tool_calls=[])


class FakeChatModel:
    """测试替身：analysis 走 ainvoke，聊天 planner 走 bind_tools().ainvoke，
    最终回答走 astream；不会访问网络。"""

    def __init__(self) -> None:
        self.planner_calls = 0
        self.tool_call_counter = 0
        self.analysis_responses = [
            (
                '{"fault_type":"远程接入","priority_suggestion":"P2",'
                '"possible_causes":["VPN 配置损坏","本地网络异常"],'
                '"analysis":"基于工单、知识库与历史工单的综合分析。",'
                '"steps":["检查本地网络","重启 VPN 客户端","联系管理员核查账号"]}'
            )
        ]
        self.final_text: str | None = None

    def _tool_call(self, name: str, args: dict[str, Any], prefix: str) -> AIMessage:
        self.tool_call_counter += 1
        return AIMessage(
            content="",
            tool_calls=[
                {
                    "name": name,
                    "args": args,
                    "id": f"call_{prefix}_{self.tool_call_counter}",
                    "type": "tool_call",
                }
            ],
        )

    def bind_tools(self, tools):
        return FakeBoundPlanner(self)

    async def ainvoke(self, messages):
        response = self.analysis_responses[0]
        if len(self.analysis_responses) > 1:
            response = self.analysis_responses.pop(0)
        return AIMessage(content=response)

    async def astream(self, messages):
        if self.final_text is not None:
            text = self.final_text
        else:
            tool_messages = [m for m in messages if isinstance(m, ToolMessage)]
            if any('"ok": false' in str(m.content) for m in tool_messages):
                text = "我无法访问该工单或相关信息，请确认权限或稍后重试。"
            elif tool_messages:
                text = "根据工具返回的信息，建议先检查本地网络，然后重启客户端并重新导入配置。"
            else:
                text = "你好，我可以协助分析 IT 运维问题，请描述故障现象。"
        for start in range(0, len(text), 4):
            yield AIMessageChunk(content=text[start : start + 4])


@pytest.fixture
def fake_embedding() -> FakeEmbeddingProvider:
    return FakeEmbeddingProvider(dim=32)


@pytest.fixture
def fake_chat() -> FakeChatModel:
    return FakeChatModel()


@pytest.fixture
def app_factory(test_db_url: str, tmp_path: Path, fake_embedding: FakeEmbeddingProvider):
    created: list[Any] = []

    def _make(
        *,
        chat_model: Any = None,
        embedding_provider: Any = None,
        vector_store: Any = None,
        worker_enabled: bool = False,
        **overrides: Any,
    ):
        unique = uuid.uuid4().hex[:10]
        values: dict[str, Any] = {
            "mysql_url": test_db_url,
            "app_env": "test",
            "jwt_secret": TEST_JWT_SECRET,
            "embedding_dim": 32,
            "milvus_uri": str(tmp_path / f"milvus-{unique}.db"),
            "milvus_collection": f"kb_{unique}",
            "upload_dir": str(tmp_path / f"uploads-{unique}"),
            "chat_model": "test-chat-model",
            "worker_enabled": worker_enabled,
            "worker_poll_interval_seconds": 0.05,
            "worker_heartbeat_seconds": 0.5,
            "worker_stale_seconds": 2.0,
        }
        values.update(overrides)
        settings = Settings(**values)
        app = create_app(
            settings,
            embedding_provider=embedding_provider or fake_embedding,
            vector_store=vector_store,
            chat_model=chat_model or FakeChatModel(),
        )
        created.append(app)
        return app

    yield _make


@pytest.fixture
def client_factory(app_factory):
    clients: list[TestClient] = []

    def _make(**kwargs):
        app = app_factory(**kwargs)
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client, app

    yield _make
    for client in reversed(clients):
        client.__exit__(None, None, None)


@pytest.fixture
def client(client_factory):
    client, _ = client_factory()
    return client
