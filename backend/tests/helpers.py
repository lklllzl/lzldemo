from __future__ import annotations

import json
from typing import Any


ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "Admin@123456"


def login(client, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    assert response.json()["code"] == 0, response.text
    token = response.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def assert_error(response, code: int, http_status: int | None = None) -> dict[str, Any]:
    if http_status is not None:
        assert response.status_code == http_status, response.text
    body = response.json()
    assert body["code"] == code, body
    assert set(body) >= {"code", "message", "data"}
    return body


def register_user(client, admin_headers, username: str, role: str = "user", password: str = "User@123456"):
    response = client.post(
        "/api/auth/register",
        headers=admin_headers,
        json={"username": username, "password": password, "role": role},
    )
    assert response.json()["code"] == 0, response.text
    return response.json()["data"]


def create_ticket(
    client,
    headers,
    *,
    title: str = "VPN 无法连接",
    description: str = "客户端提示连接超时",
    fault_type: str = "远程接入",
    priority: str = "P2",
) -> dict[str, Any]:
    response = client.post(
        "/api/tickets",
        headers=headers,
        json={
            "title": title,
            "description": description,
            "fault_type": fault_type,
            "priority": priority,
        },
    )
    assert response.json()["code"] == 0, response.text
    return response.json()["data"]


def create_conversation(client, headers, **body) -> dict[str, Any]:
    response = client.post("/api/chat/sessions", headers=headers, json=body)
    assert response.json()["code"] == 0, response.text
    return response.json()["data"]


def read_sse(client, path: str, headers, body: dict) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    with client.stream("POST", path, headers=headers, json=body) as response:
        assert response.status_code == 200, response.read()
        event: str | None = None
        for line in response.iter_lines():
            if line.startswith("event: "):
                event = line[len("event: ") :]
            elif line.startswith("data: "):
                assert event is not None
                events.append((event, json.loads(line[len("data: ") :])))
    return events


def event_names(events: list[tuple[str, dict[str, Any]]]) -> list[str]:
    return [name for name, _ in events]
