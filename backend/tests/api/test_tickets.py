from __future__ import annotations

from sqlalchemy import text

from tests.helpers import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    assert_error,
    create_ticket,
    login,
    register_user,
)


def _setup(client):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    user = register_user(client, admin, "normal1")
    user_headers = login(client, "normal1", "User@123456")
    admin_me = client.get("/api/auth/me", headers=admin).json()["data"]
    return admin, admin_me, user, user_headers


def test_create_list_and_row_level_isolation(client):
    admin, admin_me, user, user_headers = _setup(client)
    own = create_ticket(client, user_headers)
    admin_ticket = create_ticket(client, admin, title="管理员工单", fault_type="账号权限", priority="P3")
    assert own["ticket_no"].startswith("TK")
    assert own["creator_id"] == user["id"]
    assert own["status"] == "pending"

    listing = client.get("/api/tickets", headers=user_headers).json()["data"]
    assert listing["total"] == 1
    assert [item["id"] for item in listing["list"]] == [own["id"]]
    # 普通用户传入其他 creator_id 也不会越权
    listing = client.get(
        "/api/tickets",
        headers=user_headers,
        params={"creator_id": admin_me["id"]},
    ).json()["data"]
    assert listing["total"] == 1

    admin_listing = client.get("/api/tickets", headers=admin).json()["data"]
    assert admin_listing["total"] == 2
    assert_error(client.get(f"/api/tickets/{admin_ticket['id']}", headers=user_headers), 2003, 403)
    assert_error(
        client.put(f"/api/tickets/{own['id']}", headers=user_headers, json={"priority": "P1"}),
        2003,
        403,
    )
    assert_error(
        client.patch(
            f"/api/tickets/{own['id']}/status",
            headers=user_headers,
            json={"status": "processing"},
        ),
        2003,
        403,
    )
    assert_error(
        client.patch(f"/api/tickets/{own['id']}/delete", headers=user_headers),
        2003,
        403,
    )
    detail = client.get(f"/api/tickets/{own['id']}", headers=user_headers).json()["data"]
    assert detail["status_logs"] == []


def test_pagination_filtering_and_validation(client):
    admin, _, _, user_headers = _setup(client)
    made = []
    for index in range(5):
        made.append(
            create_ticket(
                client,
                user_headers,
                title=("VPN 故障" if index < 2 else f"打印机故障 {index}"),
                description="客户端提示连接超时" if index < 2 else "打印机显示离线",
                fault_type="远程接入" if index < 2 else "硬件外设",
                priority="P2" if index < 2 else "P4",
            )
        )
    processing = client.patch(
        f"/api/tickets/{made[0]['id']}/status",
        headers=admin,
        json={"status": "processing"},
    )
    assert processing.json()["code"] == 0

    page1 = client.get(
        "/api/tickets", headers=user_headers, params={"page": 1, "page_size": 2}
    ).json()["data"]
    page2 = client.get(
        "/api/tickets", headers=user_headers, params={"page": 2, "page_size": 2}
    ).json()["data"]
    assert page1["total"] == page2["total"] == 5
    assert len(page1["list"]) == len(page2["list"]) == 2
    assert {item["id"] for item in page1["list"]}.isdisjoint({item["id"] for item in page2["list"]})

    filtered = client.get(
        "/api/tickets",
        headers=user_headers,
        params={"status": "processing", "fault_type": "远程接入", "priority": "P2", "keyword": "VPN"},
    ).json()["data"]
    assert filtered["total"] == 1
    assert filtered["list"][0]["id"] == made[0]["id"]
    assert filtered["list"][0]["status"] == "processing"

    clamped = client.get(
        "/api/tickets", headers=user_headers, params={"page_size": 5000}
    ).json()["data"]
    assert clamped["page_size"] == 100
    assert_error(
        client.get("/api/tickets", headers=user_headers, params={"status": "unknown"}),
        1001,
    )
    assert_error(
        client.get("/api/tickets", headers=user_headers, params={"page": 0}),
        1001,
    )
    assert len({item["ticket_no"] for item in
                client.get("/api/tickets", headers=user_headers, params={"page_size": 100}).json()["data"]["list"]}) == 5


def test_status_machine_solution_immutability_and_logs(client):
    admin, _, _, user_headers = _setup(client)
    ticket = create_ticket(client, user_headers)
    ticket_id = ticket["id"]
    assert_error(
        client.patch(f"/api/tickets/{ticket_id}/status", headers=admin, json={"status": "resolved"}),
        4001,
    )
    updated = client.put(
        f"/api/tickets/{ticket_id}", headers=admin, json={"priority": "P1", "description": "更新后的故障描述"}
    )
    assert updated.json()["code"] == 0

    to_processing = client.patch(
        f"/api/tickets/{ticket_id}/status", headers=admin, json={"status": "processing"}
    )
    assert to_processing.json()["data"]["status"] == "processing"
    assert_error(
        client.patch(f"/api/tickets/{ticket_id}/status", headers=admin, json={"status": "resolved"}),
        4003,
    )
    assert_error(
        client.patch(f"/api/tickets/{ticket_id}/close", headers=admin),
        4001,
    )

    resolved = client.patch(
        f"/api/tickets/{ticket_id}/status",
        headers=admin,
        json={"status": "resolved", "solution": "重新导入 VPN 配置"},
    ).json()["data"]
    assert resolved["status"] == "resolved"
    assert resolved["solution"] == "重新导入 VPN 配置"
    assert resolved["resolved_at"] is not None
    first_resolved_at = resolved["resolved_at"]

    reopened = client.patch(
        f"/api/tickets/{ticket_id}/status", headers=admin, json={"status": "processing"}
    ).json()["data"]
    assert reopened["status"] == "processing"
    assert reopened["resolved_at"] == first_resolved_at
    resolved_again = client.patch(
        f"/api/tickets/{ticket_id}/status",
        headers=admin,
        json={"status": "resolved", "solution": "更新配置后恢复"},
    ).json()["data"]
    assert resolved_again["solution"] == "更新配置后恢复"
    closed = client.patch(f"/api/tickets/{ticket_id}/close", headers=admin).json()["data"]
    assert closed["status"] == "closed"

    detail = client.get(f"/api/tickets/{ticket_id}", headers=admin).json()["data"]
    assert [item["to_status"] for item in detail["status_logs"]] == [
        "processing",
        "resolved",
        "processing",
        "resolved",
        "closed",
    ]
    assert_error(
        client.put(f"/api/tickets/{ticket_id}", headers=admin, json={"priority": "P2"}),
        4002,
    )
    assert_error(
        client.patch(f"/api/tickets/{ticket_id}/status", headers=admin, json={"status": "closed"}),
        4001,
    )
    assert_error(
        client.put(f"/api/tickets/{ticket_id}", headers=admin, json={}),
        1001,
    )
    assert_error(
        client.get("/api/tickets/999999", headers=admin),
        3001,
        404,
    )


def test_soft_delete_keeps_row_and_no_physical_delete_route(client, sync_engine):
    admin, _, _, user_headers = _setup(client)
    ticket = create_ticket(client, user_headers)
    ticket_id = ticket["id"]
    deleted = client.patch(f"/api/tickets/{ticket_id}/delete", headers=admin)
    assert deleted.json()["code"] == 0
    assert deleted.json()["data"] == {"id": ticket_id, "deleted": True}
    assert_error(client.get(f"/api/tickets/{ticket_id}", headers=user_headers), 3001, 404)
    assert client.get("/api/tickets", headers=user_headers).json()["data"]["total"] == 0
    assert_error(
        client.patch(f"/api/tickets/{ticket_id}/delete", headers=admin),
        4004,
    )

    # 没有物理 DELETE 路由，请求不会落到删除逻辑
    no_route = client.delete(f"/api/tickets/{ticket_id}", headers=admin)
    assert no_route.json()["code"] == 1001
    with sync_engine.connect() as connection:
        row = connection.execute(
            text("SELECT is_deleted FROM tickets WHERE id = :id"), {"id": ticket_id}
        ).one()
    assert bool(row[0]) is True


def test_validation_error_uses_api_response(client):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    response = client.post(
        "/api/tickets",
        headers=admin,
        json={"title": "", "description": "x", "fault_type": "远程接入", "priority": "P2"},
    )
    body = assert_error(response, 1001)
    assert response.status_code == 200
    assert "errors" in body["data"]
    assert "loc" in body["data"]["errors"][0]
