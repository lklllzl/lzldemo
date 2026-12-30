from __future__ import annotations

import json

from sqlalchemy import text

from tests.helpers import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    assert_error,
    login,
    register_user,
)
from tests.pdf_utils import make_simple_pdf


KB_TEXT = "vpn-timeout-check-local-network-restart-vpn-client"


def _text_doc(content: str = KB_TEXT, **overrides):
    payload = {
        "title": "VPN 排查手册",
        "category": "远程接入",
        "content": content,
        "source": "内部手册",
        "version": "v1.0",
        "author": "运维组",
    }
    payload.update(overrides)
    return payload


def _milvus_hits(client, vector: list[float], category: str | None = None, top_k: int = 20):
    async def _search():
        return await client.app.state.vector_store.search(vector, top_k=top_k, category=category)

    return client.portal.call(_search)


def test_text_ingest_list_detail_and_permissions(client, fake_embedding):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    normal = register_user(client, admin, "normal1")
    user_headers = login(client, "normal1", "User@123456")

    denied = client.post("/api/knowledge/text", headers=user_headers, json=_text_doc())
    assert_error(denied, 2003, 403)

    response = client.post("/api/knowledge/text", headers=admin, json=_text_doc())
    data = response.json()["data"]
    assert data["vector_status"] == "indexed"
    assert data["chunk_count"] >= 1
    assert data["category"] == "远程接入"
    assert data["content_hash"]

    duplicate = client.post("/api/knowledge/text", headers=admin, json=_text_doc())
    assert_error(duplicate, 3002)

    assert_error(
        client.post(
            "/api/knowledge/text",
            headers=admin,
            json=_text_doc(content="   "),
        ),
        1001,
    )
    assert_error(
        client.post(
            "/api/knowledge/text",
            headers=admin,
            json=_text_doc(category="不存在的分类"),
        ),
        1001,
    )

    listing = client.get(
        "/api/knowledge", headers=user_headers, params={"category": "远程接入", "keyword": "VPN"}
    ).json()["data"]
    assert listing["total"] == 1
    assert listing["list"][0]["id"] == data["id"]
    detail = client.get(f"/api/knowledge/{data['id']}", headers=user_headers)
    assert detail.json()["code"] == 0
    hits = _milvus_hits(client, fake_embedding.vector(KB_TEXT), "远程接入")
    assert any(hit.document_id == data["id"] for hit in hits)


def test_file_ingest_and_delete_syncs_mysql_milvus_and_disk(
    client, fake_embedding, sync_engine
):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    response = client.post(
        "/api/knowledge/file",
        headers=admin,
        data={"title": "WiFi 上传文档", "category": "网络故障", "source": "上传"},
        files={"file": ("wifi.txt", ("wifi-connected-but-intranet-down-check-dns " * 3).encode(), "text/plain")},
    )
    body = response.json()
    assert body["code"] == 0, body
    data = body["data"]
    assert data["source_type"] == "txt"
    assert data["vector_status"] == "indexed"
    stored_file = client.app.state.settings.upload_dir / data["source_path"]
    assert stored_file.exists()
    with sync_engine.connect() as connection:
        vector_ids = [
            row[0]
            for row in connection.execute(
                text("SELECT vector_id FROM knowledge_chunks WHERE document_id = :id"),
                {"id": data["id"]},
            )
        ]
    assert vector_ids
    content = "wifi-connected-but-intranet-down-check-dns " * 3
    hits = _milvus_hits(client, fake_embedding.vector(content), "网络故障")
    assert {hit.vector_id for hit in hits} == set(vector_ids)

    deleted = client.delete(f"/api/knowledge/{data['id']}", headers=admin)
    assert deleted.json()["code"] == 0
    assert_error(client.get(f"/api/knowledge/{data['id']}", headers=admin), 3001, 404)
    assert not stored_file.exists()
    with sync_engine.connect() as connection:
        assert connection.execute(
            text("SELECT COUNT(*) FROM knowledge_documents WHERE id = :id"), {"id": data["id"]}
        ).scalar_one() == 0
        assert connection.execute(
            text("SELECT COUNT(*) FROM knowledge_chunks WHERE document_id = :id"), {"id": data["id"]}
        ).scalar_one() == 0
    hits_after = _milvus_hits(client, fake_embedding.vector(content), "网络故障", top_k=20)
    assert hits_after == []
    assert_error(client.delete(f"/api/knowledge/{data['id']}", headers=admin), 3001, 404)


def test_reindex_replaces_vectors(client, fake_embedding, sync_engine):
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    response = client.post("/api/knowledge/text", headers=admin, json=_text_doc())
    doc = response.json()["data"]
    with sync_engine.connect() as connection:
        old_ids = {
            row[0]
            for row in connection.execute(
                text("SELECT vector_id FROM knowledge_chunks WHERE document_id = :id"),
                {"id": doc["id"]},
            )
        }
    rebuilt = client.post(f"/api/knowledge/{doc['id']}/reindex", headers=admin)
    assert rebuilt.json()["code"] == 0, rebuilt.text
    assert rebuilt.json()["data"]["vector_status"] == "indexed"
    with sync_engine.connect() as connection:
        new_ids = {
            row[0]
            for row in connection.execute(
                text("SELECT vector_id FROM knowledge_chunks WHERE document_id = :id"),
                {"id": doc["id"]},
            )
        }
    assert old_ids and new_ids
    assert old_ids.isdisjoint(new_ids)
    hits = _milvus_hits(client, fake_embedding.vector(KB_TEXT), "远程接入")
    assert {hit.vector_id for hit in hits} == new_ids
    assert_error(client.post("/api/knowledge/999999/reindex", headers=admin), 3001, 404)


def test_file_type_size_encoding_and_pdf(client_factory, sync_engine):
    client, _ = client_factory(max_upload_mb=1)
    admin = login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    form = {"title": "非法文件", "category": "网络故障"}
    assert_error(
        client.post(
            "/api/knowledge/file",
            headers=admin,
            data=form,
            files={"file": ("virus.exe", b"MZ", "application/octet-stream")},
        ),
        1002,
    )
    assert_error(
        client.post(
            "/api/knowledge/file",
            headers=admin,
            data=form,
            files={"file": ("big.txt", b"a" * (1024 * 1024 + 1), "text/plain")},
        ),
        1003,
    )
    assert_error(
        client.post(
            "/api/knowledge/file",
            headers=admin,
            data=form,
            files={"file": ("bad.txt", b"\xff\xff\xff", "text/plain")},
        ),
        1004,
    )
    assert_error(
        client.post(
            "/api/knowledge/file",
            headers=admin,
            data=form,
            files={"file": ("empty.txt", b"", "text/plain")},
        ),
        1004,
    )

    pdf_content = "VPN timeout check local network"
    response = client.post(
        "/api/knowledge/file",
        headers=admin,
        data={"title": "VPN PDF 手册", "category": "远程接入"},
        files={"file": ("vpn.pdf", make_simple_pdf(pdf_content), "application/pdf")},
    )
    body = response.json()
    assert body["code"] == 0, body
    pdf_doc = body["data"]
    assert pdf_doc["source_type"] == "pdf"
    assert pdf_doc["vector_status"] == "indexed"
    with sync_engine.connect() as connection:
        raw_metadata = connection.execute(
            text("SELECT metadata_json FROM knowledge_chunks WHERE document_id = :id LIMIT 1"),
            {"id": pdf_doc["id"]},
        ).scalar_one()
    metadata = json.loads(raw_metadata) if isinstance(raw_metadata, str) else raw_metadata
    assert metadata["page"] == 1

