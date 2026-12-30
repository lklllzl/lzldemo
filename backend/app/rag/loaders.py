from __future__ import annotations

import re
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from app.core.errors import AppError, ErrorCode
from app.models.enums import KnowledgeSourceType


ALLOWED_FILE_EXTENSIONS: dict[str, KnowledgeSourceType] = {
    ".md": KnowledgeSourceType.MD,
    ".txt": KnowledgeSourceType.TXT,
    ".pdf": KnowledgeSourceType.PDF,
}


@dataclass(slots=True)
class ParsedBlock:
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ParsedDocument:
    source_type: KnowledgeSourceType
    blocks: list[ParsedBlock]
    content: str


def normalize_text(raw: str) -> str:
    text = raw.replace("\ufeff", "").replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def detect_file_type(filename: str | None) -> KnowledgeSourceType:
    suffix = Path(filename or "").suffix.lower()
    source_type = ALLOWED_FILE_EXTENSIONS.get(suffix)
    if source_type is None:
        raise AppError(
            ErrorCode.UNSUPPORTED_FILE_TYPE,
            "仅支持 .md、.txt、.pdf 文件",
        )
    return source_type


def parse_document_bytes(filename: str | None, data: bytes) -> ParsedDocument:
    source_type = detect_file_type(filename)
    if not data:
        raise AppError(ErrorCode.FILE_CONTENT_INVALID, "文件内容为空")
    if source_type == KnowledgeSourceType.PDF:
        blocks = _parse_pdf(data)
    else:
        blocks = _parse_text(data)
    blocks = [block for block in blocks if block.text]
    content = "\n\n".join(block.text for block in blocks)
    if not content:
        raise AppError(ErrorCode.FILE_CONTENT_INVALID, "文件解析后没有可用正文")
    return ParsedDocument(source_type=source_type, blocks=blocks, content=content)


def _parse_text(data: bytes) -> list[ParsedBlock]:
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError(ErrorCode.FILE_CONTENT_INVALID, "文本文件必须使用 UTF-8 编码") from exc
    normalized = normalize_text(decoded)
    return [ParsedBlock(normalized)] if normalized else []


def _parse_pdf(data: bytes) -> list[ParsedBlock]:
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise AppError(ErrorCode.FILE_CONTENT_INVALID, "不支持加密 PDF")
        blocks: list[ParsedBlock] = []
        for index, page in enumerate(reader.pages, start=1):
            text = normalize_text(page.extract_text() or "")
            if text:
                blocks.append(ParsedBlock(text=text, metadata={"page": index}))
        return blocks
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            ErrorCode.FILE_CONTENT_INVALID,
            "PDF 解析失败",
            log_detail=f"{type(exc).__name__}: {exc}",
        ) from exc

