from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.agent.state import merge_sources, merge_warnings
from app.core.config import Settings
from app.core.errors import AppError, ErrorCode, http_status_for
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_password,
    verify_password,
)
from app.rag.loaders import normalize_text
from app.services.history_search_service import tokenize
from langchain_text_splitters import RecursiveCharacterTextSplitter


def test_missing_required_settings_fails_fast(monkeypatch):
    for name in (
        "APP_ENV",
        "MYSQL_URL",
        "JWT_SECRET",
        "CHAT_BASE_URL",
        "CHAT_API_KEY",
        "CHAT_MODEL",
        "EMBEDDING_BASE_URL",
        "EMBEDDING_API_KEY",
        "EMBEDDING_MODEL",
        "EMBEDDING_DIM",
        "MILVUS_URI",
        "MILVUS_COLLECTION",
        "UPLOAD_DIR",
    ):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_cors_origin_parsing_rejects_wildcard():
    assert Settings._parse_origins("http://a.test, https://b.test") == [
        "http://a.test",
        "https://b.test",
    ]
    assert Settings._parse_origins('["http://a.test"]') == ["http://a.test"]
    with pytest.raises(ValueError):
        Settings._parse_origins("*")
    with pytest.raises(ValueError):
        Settings._parse_origins("ftp://a.test")


def test_password_hashing_and_limits():
    digest = hash_password("Correct@123456")
    assert digest.startswith("$2b$")
    assert verify_password("Correct@123456", digest)
    assert not verify_password("wrong", digest)
    with pytest.raises(ValueError):
        validate_password("short")
    with pytest.raises(ValueError):
        validate_password("密" * 30)  # > 72 UTF-8 bytes


def test_jwt_round_trip_and_expiry():
    secret = "unit-test-secret-0123456789abcdef0123456789abcdef"
    token, claims = create_access_token(7, secret, 5)
    decoded = decode_access_token(token, secret)
    assert decoded.user_id == 7
    assert decoded.jti == claims.jti
    expired, _ = create_access_token(7, secret, -1)
    with pytest.raises(AppError) as exc_info:
        decode_access_token(expired, secret)
    assert exc_info.value.code == ErrorCode.TOKEN_EXPIRED
    with pytest.raises(AppError) as exc_info:
        decode_access_token(token + "tampered", secret)
    assert exc_info.value.code == ErrorCode.INVALID_CREDENTIALS


def test_error_http_mapping():
    assert http_status_for(ErrorCode.INVALID_CREDENTIALS) == 401
    assert http_status_for(ErrorCode.TOKEN_EXPIRED) == 401
    assert http_status_for(ErrorCode.FORBIDDEN) == 403
    assert http_status_for(ErrorCode.ACCOUNT_DISABLED) == 403
    assert http_status_for(ErrorCode.RESOURCE_NOT_FOUND) == 404
    assert http_status_for(ErrorCode.INVALID_STATUS_TRANSITION) == 200
    assert http_status_for(ErrorCode.VECTOR_STORE_UNAVAILABLE) == 200
    assert http_status_for(ErrorCode.INTERNAL_ERROR) == 500


def test_tokenize_and_normalize_text():
    tokens = tokenize("VPN 无法连接，VPN 客户端超时")
    assert "vpn" in tokens
    assert "无法" in tokens and "连接" in tokens
    text = normalize_text("\ufeff第一行  \r\n\r\n\r\n第二行\r\n")
    assert text == "第一行\n\n第二行"


def test_merge_sources_and_warnings_deduplicate():
    sources = merge_sources(
        [{"type": "knowledge", "document_id": 1, "chunk_id": "a", "title": "A"}],
        [
            {"type": "knowledge", "document_id": 1, "chunk_id": "a", "title": "A"},
            {"type": "history_ticket", "ticket_no": "TK1", "title": "H"},
        ],
    )
    assert len(sources) == 2
    warnings = merge_warnings([{"code": 5004, "message": "x"}], [{"code": 5004, "message": "y"}])
    assert warnings == [{"code": 5004, "message": "x"}]


def test_text_splitter_is_imported_from_new_package():
    splitter = RecursiveCharacterTextSplitter(chunk_size=50, chunk_overlap=5)
    assert len(splitter.split_text("测试" * 60)) > 1

