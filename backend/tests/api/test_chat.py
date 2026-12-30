from __future__ import annotations

from langchain_core.messages import AIMessageChunk
from sqlalchemy import text

from tests.conftest import FakeChatModel
from tests.helpers import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    assert_error,
    create_conversation,
    create_ticket,
    event_names,
    login,
    read_sse,
    register_user,
)


KB_CHAT_TEXT = "vpn-timeout-check-local-network-restart-vpn-client"


def _conversation(client, headers, **body):
    return create_conversation(client, headers, **body)["id"]


def test_stream_no_tool_and_history_persistence(client):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    conversation_id = _conversation(client, admin)
    events = read_sse(
        client,
        f"/api/chat/sessions/{conversation_id}/stream",
        admin,
        {"content": "你好"},
    )
    names = event_names(events)
    assert names[0] == "sources"
    assert "token" in names
    assert names[-1] == "done"
    assert "tool_call" not in names and "tool_result" not in names
    done = events[-1][1]
    assert done["status"] == "completed"
    assert done["finish_reason"] == "stop"
    assert done["message_id"]

    history = client.get(
        f"/api/chat/sessions/{conversation_id}/messages", headers=admin
    ).json()["data"]
    assert history["total"] == 2
    assert [item["role"] for item in history["list"]] == ["user", "assistant"]
    assert all(item["status"] == "completed" for item in history["list"])
    assert history["list"][1]["content"]
    sessions = client.get("/api/chat/sessions", headers=admin).json()["data"]
    assert sessions["list"][0]["title"] == "你好"


def test_stream_knowledge_tool_emits_sources_and_persists(client, fake_embedding):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    knowledge = client.post(
        "/api/knowledge/text",
        headers=admin,
        json={
            "title": "VPN 工具手册",
            "category": "远程接入",
            "content": KB_CHAT_TEXT,
            "source": "内部手册",
        },
    ).json()["data"]
    conversation_id = _conversation(client, admin)
    events = read_sse(
        client,
        f"/api/chat/sessions/{conversation_id}/stream",
        admin,
        {"content": f"知识 {KB_CHAT_TEXT}"},
    )
    names = event_names(events)
    assert names[:2] == ["tool_call", "tool_result"]
    assert names.index("tool_result") < names.index("sources") < names.index("token")
    assert names[-1] == "done"
    tool_result = events[1][1]
    assert tool_result["ok"] is True
    assert tool_result["count"] >= 1
    sources = next(data for name, data in events if name == "sources")["sources"]
    assert sources[0]["type"] == "knowledge"
    assert sources[0]["document_id"] == knowledge["id"]
    assert sources[0]["chunk_id"]
    assert events[-1][1]["status"] == "completed"

    history = client.get(
        f"/api/chat/sessions/{conversation_id}/messages", headers=admin
    ).json()["data"]
    assistant = history["list"][-1]
    assert assistant["status"] == "completed"
    assert assistant["tool_calls_json"][0]["name"] == "search_knowledge"
    assert assistant["tool_results_json"][0]["ok"] is True
    assert assistant["sources_json"][0]["type"] == "knowledge"
    assert assistant["model_name"] == "test-chat-model"
    assert assistant["latency_ms"] is not None


def test_query_ticket_tool_is_authorized_for_current_user(client):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    register_user(client, admin, "normal1")
    user_headers = login(client, "normal1", "User@123456")
    own = create_ticket(client, user_headers)
    admin_ticket = create_ticket(client, admin, title="管理员私有")

    allowed_conv = _conversation(client, user_headers)
    allowed_events = read_sse(
        client,
        f"/api/chat/sessions/{allowed_conv}/stream",
        user_headers,
        {"content": f"查询工单 {own['id']}"},
    )
    allowed_result = next(data for name, data in allowed_events if name == "tool_result")
    assert allowed_result["ok"] is True and allowed_result["count"] == 1
    assert allowed_events[-1][1]["status"] == "completed"

    denied_conv = _conversation(client, user_headers)
    denied_events = read_sse(
        client,
        f"/api/chat/sessions/{denied_conv}/stream",
        user_headers,
        {"content": f"查询工单 {admin_ticket['id']}"},
    )
    denied_result = next(data for name, data in denied_events if name == "tool_result")
    assert denied_result["ok"] is False
    assert denied_result["error_code"] == 2003
    assert denied_events[-1][1]["status"] == "completed"
    assert [item["code"] for item in denied_events[-1][1]["warnings"]] == [2003]
    history = client.get(
        f"/api/chat/sessions/{denied_conv}/messages", headers=user_headers
    ).json()["data"]
    assistant = history["list"][-1]
    assert assistant["status"] == "completed"
    assert assistant["tool_results_json"][0]["ok"] is False
    assert "无法访问" in assistant["content"]


def test_search_history_tool_returns_citable_history(client):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    history = create_ticket(
        client,
        admin,
        title="VPN 历史工单",
        description="VPN 客户端超时",
    )
    client.patch(
        f"/api/tickets/{history['id']}/status", headers=admin, json={"status": "processing"}
    )
    client.patch(
        f"/api/tickets/{history['id']}/status",
        headers=admin,
        json={"status": "resolved", "solution": "重启 VPN 客户端"},
    )
    conversation_id = _conversation(client, admin)
    events = read_sse(
        client,
        f"/api/chat/sessions/{conversation_id}/stream",
        admin,
        {"content": "历史 VPN"},
    )
    tool_result = next(data for name, data in events if name == "tool_result")
    assert tool_result["ok"] is True and tool_result["count"] >= 1
    sources = next(data for name, data in events if name == "sources")["sources"]
    assert sources[0]["type"] == "history_ticket"
    assert sources[0]["ticket_no"] == history["ticket_no"]


def test_non_stream_multi_turn_and_history(client):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    conversation_id = _conversation(client, admin)
    first = client.post(
        f"/api/chat/sessions/{conversation_id}/messages",
        headers=admin,
        json={"content": "你好"},
    ).json()
    assert first["code"] == 0
    assert first["data"]["role"] == "assistant"
    assert first["data"]["status"] == "completed"
    second = client.post(
        f"/api/chat/sessions/{conversation_id}/messages",
        headers=admin,
        json={"content": "再总结一下"},
    ).json()
    assert second["code"] == 0
    history = client.get(
        f"/api/chat/sessions/{conversation_id}/messages", headers=admin
    ).json()["data"]
    assert history["total"] == 4
    assert [item["role"] for item in history["list"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert history["list"][-1]["latency_ms"] is not None


def test_conversation_ownership_admin_audit_and_cascade_delete(
    client, sync_engine
):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    register_user(client, admin, "normal1")
    user_headers = login(client, "normal1", "User@123456")
    admin_ticket = create_ticket(client, admin)
    denied = client.post(
        "/api/chat/sessions", headers=user_headers, json={"ticket_id": admin_ticket["id"]}
    )
    assert_error(denied, 2003, 403)

    admin_conv = _conversation(client, admin)
    response = client.post(
        f"/api/chat/sessions/{admin_conv}/messages",
        headers=admin,
        json={"content": "你好"},
    )
    assert response.json()["code"] == 0
    assert_error(
        client.get(f"/api/chat/sessions/{admin_conv}/messages", headers=user_headers),
        2003,
        403,
    )
    assert_error(
        client.post(
            f"/api/chat/sessions/{admin_conv}/messages",
            headers=user_headers,
            json={"content": "越权"},
        ),
        2003,
        403,
    )
    assert_error(
        client.post(
            f"/api/chat/sessions/{admin_conv}/stream",
            headers=user_headers,
            json={"content": "越权"},
        ),
        2003,
        403,
    )
    assert_error(client.delete(f"/api/chat/sessions/{admin_conv}", headers=user_headers), 2003, 403)

    user_conv = _conversation(client, user_headers)
    client.post(
        f"/api/chat/sessions/{user_conv}/messages",
        headers=user_headers,
        json={"content": "你好"},
    )
    user_list = client.get("/api/chat/sessions", headers=user_headers).json()["data"]
    assert [item["id"] for item in user_list["list"]] == [user_conv]
    admin_list = client.get("/api/chat/sessions", headers=admin).json()["data"]
    assert {item["id"] for item in admin_list["list"]} == {admin_conv, user_conv}
    # 管理员可审计读取，但不能代替用户发送或删除
    assert (
        client.get(f"/api/chat/sessions/{user_conv}/messages", headers=admin).json()["code"]
        == 0
    )
    assert_error(
        client.post(
            f"/api/chat/sessions/{user_conv}/messages",
            headers=admin,
            json={"content": "管理员不能代发"},
        ),
        2003,
        403,
    )
    assert_error(client.delete(f"/api/chat/sessions/{user_conv}", headers=admin), 2003, 403)

    deleted = client.delete(f"/api/chat/sessions/{user_conv}", headers=user_headers)
    assert deleted.json()["code"] == 0
    assert_error(
        client.get(f"/api/chat/sessions/{user_conv}/messages", headers=user_headers),
        3001,
        404,
    )
    with sync_engine.connect() as connection:
        assert connection.execute(
            text("SELECT COUNT(*) FROM messages WHERE conversation_id = :id"),
            {"id": user_conv},
        ).scalar_one() == 0


class AlwaysToolsChat(FakeChatModel):
    def bind_tools(self, tools):
        owner = self

        class Bound:
            async def ainvoke(self, messages):
                owner.planner_calls += 1
                return owner._tool_call("search_knowledge", {"query": "same-query"}, "dup")

        return Bound()


def test_max_tool_rounds_and_duplicate_call_guard(client_factory):
    chat = AlwaysToolsChat()
    client, _ = client_factory(chat_model=chat)
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    conversation_id = _conversation(client, admin)
    events = read_sse(
        client,
        f"/api/chat/sessions/{conversation_id}/stream",
        admin,
        {"content": "请一直调用工具"},
    )
    names = event_names(events)
    results = [data for name, data in events if name == "tool_result"]
    assert len([name for name in names if name == "tool_call"]) == 3
    assert [item["ok"] for item in results] == [True, False, False]
    assert [item["error_code"] for item in results] == [None, 5004, 5004]
    done = events[-1][1]
    assert done["status"] == "completed"
    assert done["finish_reason"] == "tool_limit"
    assert [item["code"] for item in done["warnings"]] == [5004]
    assert chat.planner_calls == 3


class FailingFinalChat(FakeChatModel):
    async def astream(self, messages):
        yield AIMessageChunk(content="部分回答")
        raise RuntimeError("simulated model failure")


def test_stream_model_failure_emits_error_then_done_and_persists_partial(
    client_factory,
):
    client, _ = client_factory(chat_model=FailingFinalChat())
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    conversation_id = _conversation(client, admin)
    events = read_sse(
        client,
        f"/api/chat/sessions/{conversation_id}/stream",
        admin,
        {"content": "你好"},
    )
    names = event_names(events)
    assert names[-2:] == ["error", "done"]
    assert events[-2][1]["code"] == 5007
    assert events[-1][1]["status"] == "partial"
    assert events[-1][1]["message_id"]
    history = client.get(
        f"/api/chat/sessions/{conversation_id}/messages", headers=admin
    ).json()["data"]
    assistant = history["list"][-1]
    assert assistant["role"] == "assistant"
    assert assistant["status"] == "partial"
    assert assistant["content"] == "部分回答"
    assert assistant["error_code"] == 5007
    assert assistant["error_message"]


def test_stream_requires_bearer_header_not_query_token(client):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    conversation_id = _conversation(client, admin)
    response = client.post(
        f"/api/chat/sessions/{conversation_id}/stream",
        json={"content": "你好"},
    )
    assert_error(response, 2001, 401)
    assert response.headers["content-type"].startswith("application/json")
    token = admin["Authorization"].split(" ", 1)[1]
    response = client.post(
        f"/api/chat/sessions/{conversation_id}/stream?token={token}",
        json={"content": "你好"},
    )
    assert_error(response, 2001, 401)

