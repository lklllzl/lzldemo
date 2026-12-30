from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.rag.loaders import ParsedBlock


@dataclass(slots=True)
class TextChunk:
    chunk_index: int
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


_SEPARATORS = ["\n\n", "\n", "。", "；", "！", "？", ";", ". ", "，", " ", ""]


def build_splitter(settings: Settings) -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        length_function=len,
        separators=_SEPARATORS,
        keep_separator=True,
    )


def split_blocks(blocks: list[ParsedBlock], settings: Settings) -> list[TextChunk]:
    splitter = build_splitter(settings)
    chunks: list[TextChunk] = []
    for block in blocks:
        for text in splitter.split_text(block.text):
            cleaned = text.strip()
            if not cleaned:
                continue
            metadata = dict(block.metadata)
            if "page" not in metadata:
                metadata["page"] = None
            metadata["chunk_in_block"] = len(chunks)
            chunks.append(TextChunk(chunk_index=len(chunks), content=cleaned, metadata=metadata))
    if not chunks:
        raise AppError(ErrorCode.FILE_CONTENT_INVALID, "文档切分后没有可用片段")
    return chunks

