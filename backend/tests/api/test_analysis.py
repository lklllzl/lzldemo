from __future__ import annotations

import asyncio
import time

from langchain_core.messages import AIMessage

from app.core.errors import AppError, ErrorCode
from tests.helpers import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    assert_error,
    create_ticket,
    login,
    register_user,
)


def _poll_task(client, headers, ticket_id: int, task_id: str, timeout: float = 8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(
            f"/api/tickets/{ticket_id}/analysis",
            headers=headers,
            params={"task_id": task_id},
        )
        data = response.json()["data"]
        if data["status"] in {"done", "failed"}:
            return data
        time.sleep(0.05)
    raise AssertionError("analysis task did not finish in time")


def _seed_history(client, admin, *, fault_type: str = "远程接入"):
    ticket = create_ticket(
        client,
        admin,
        title="VPN timeout history",
        description="check local network and restart vpn client",
        fault_type=fault_type,
        priority="P2",
    )
    client.patch(
        f"/api/tickets/{ticket['id']}/status", headers=admin, json={"status": "processing"}
    )
    client.patch(
        f"/api/tickets/{ticket['id']}/status",
        headers=admin,
        json={"status": "resolved", "solution": "restart vpn client after checking local network"},
    )
    return ticket


def test_analyze_task_dedupe_polling_and_access(client):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    ticket = create_ticket(client, admin)
    response = client.post(f"/api/tickets/{ticket['id']}/analyze", headers=admin)
    body = response.json()
    assert body["code"] == 0
    task_id = body["data"]["task_id"]
    assert body["data"]["status"] == "pending"
    again = client.post(f"/api/tickets/{ticket['id']}/analyze", headers=admin).json()["data"]
    assert again["task_id"] == task_id

    latest = client.get(f"/api/tickets/{ticket['id']}/analysis", headers=admin).json()["data"]
    assert latest["task_id"] == task_id
    assert latest["status"] == "pending"
    assert latest["result"] is None
    assert_error(
        client.get("/api/tickets/999999/analysis", headers=admin), 3001, 404
    )

    normal = register_user(client, admin, "normal1")
    user_headers = login(client, "normal1", "User@123456")
    own = create_ticket(client, user_headers)
    assert_error(
        client.post(f"/api/tickets/{ticket['id']}/analyze", headers=user_headers),
        2003,
        403,
    )
    assert_error(
        client.get(f"/api/tickets/{ticket['id']}/analysis", headers=user_headers),
        2003,
        403,
    )
    # 普通用户可以分析自己的工单
    own_task = client.post(f"/api/tickets/{own['id']}/analyze", headers=user_headers)
    assert own_task.json()["code"] == 0
    other = create_ticket(client, user_headers, title="另一个工单")
    assert_error(
        client.get(
            f"/api/tickets/{other['id']}/analysis",
            headers=admin,
            params={"task_id": own_task.json()["data"]["task_id"]},
        ),
        3001,
        404,
    )


def test_worker_completes_analysis_with_knowledge_and_history(
    client_factory, fake_chat
):
    client, app = client_factory(worker_enabled=True, chat_model=fake_chat)
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    title = "VPN timeout"
    description = "check local network and restart vpn client"
    query = f"{title}\n{description}"
    knowledge = client.post(
        "/api/knowledge/text",
        headers=admin,
        json={
            "title": "VPN 手册",
            "category": "远程接入",
            "content": query,
            "source": "内部手册",
        },
    )
    assert knowledge.json()["code"] == 0, knowledge.text
    history = _seed_history(client, admin)
    target = create_ticket(
        client,
        admin,
        title=title,
        description=description,
        fault_type="远程接入",
        priority="P2",
    )
    started = client.post(f"/api/tickets/{target['id']}/analyze", headers=admin)
    task_id = started.json()["data"]["task_id"]
    final = _poll_task(client, admin, target["id"], task_id)
    assert final["status"] == "done", final
    assert final["error_code"] is None
    result = final["result"]
    assert result["fault_type"] == "远程接入"
    assert result["priority_suggestion"] == "P2"
    assert result["possible_causes"]
    assert result["steps"]
    assert result["degraded"] is False
    assert result["warnings"] == []
    source_types = {item["type"] for item in result["sources"]}
    assert source_types == {"knowledge", "history_ticket"}
    knowledge_source = next(item for item in result["sources"] if item["type"] == "knowledge")
    assert knowledge_source["document_id"] == knowledge.json()["data"]["id"]
    history_source = next(
        item for item in result["sources"] if item["type"] == "history_ticket"
    )
    assert history_source["ticket_no"] == history["ticket_no"]
    ticket = client.get(f"/api/tickets/{target['id']}", headers=admin).json()["data"]
    assert ticket["ai_analysis"] == result
    assert final["attempts"] == 1
    assert final["ticket_id"] == target["id"]


def test_worker_marks_invalid_model_output_failed_without_overwriting(
    client_factory, fake_chat
):
    client, app = client_factory(worker_enabled=True, chat_model=fake_chat)
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    target = create_ticket(client, admin)
    first = client.post(f"/api/tickets/{target['id']}/analyze", headers=admin).json()["data"]
    done = _poll_task(client, admin, target["id"], first["task_id"])
    assert done["status"] == "done"
    previous = done["result"]

    class InvalidAnalysisChat:
        async def ainvoke(self, messages):
            return AIMessage(content="not json")

    app.state.chat_model = InvalidAnalysisChat()
    second = client.post(f"/api/tickets/{target['id']}/analyze", headers=admin).json()["data"]
    failed = _poll_task(client, admin, target["id"], second["task_id"])
    assert failed["status"] == "failed"
    assert failed["error_code"] == 5002
    assert failed["result"] is None
    ticket = client.get(f"/api/tickets/{target['id']}", headers=admin).json()["data"]
    assert ticket["ai_analysis"] == previous


class FailingVectorStore:
    async def search(self, embedding, *, top_k, category=None):
        raise AppError(ErrorCode.VECTOR_STORE_UNAVAILABLE)

    async def close(self):
        return None


def test_analysis_degrades_when_milvus_is_unavailable(client_factory, fake_chat):
    client, _ = client_factory(
        worker_enabled=True, chat_model=fake_chat, vector_store=FailingVectorStore()
    )
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    history = _seed_history(client, admin)
    target = create_ticket(client, admin, title="VPN timeout history")
    started = client.post(f"/api/tickets/{target['id']}/analyze", headers=admin).json()["data"]
    final = _poll_task(client, admin, target["id"], started["task_id"])
    assert final["status"] == "done"
    result = final["result"]
    assert result["degraded"] is True
    assert [item["code"] for item in result["warnings"]] == [5005]
    assert [item["type"] for item in result["sources"]] == ["history_ticket"]


class TimeoutAnalysisChat:
    async def ainvoke(self, messages):
        raise asyncio.TimeoutError()


def test_analysis_timeout_maps_to_5001(client_factory):
    client, _ = client_factory(worker_enabled=True, chat_model=TimeoutAnalysisChat())
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    ticket = create_ticket(client, admin)
    started = client.post(f"/api/tickets/{ticket['id']}/analyze", headers=admin).json()["data"]
    failed = _poll_task(client, admin, ticket["id"], started["task_id"])
    assert failed["status"] == "failed"
    assert failed["error_code"] == 5001
