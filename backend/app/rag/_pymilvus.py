from __future__ import annotations

import importlib
import os
import sys
from types import ModuleType


def load_pymilvus() -> ModuleType:
    """在导入 pymilvus 前隔离 MILVUS_URI。

    pymilvus 3.0 在导入时调用 load_dotenv() 并解析进程环境里的 MILVUS_URI，
    该变量期望远程 http(s) URI；本项目本地开发使用 milvus-lite 文件路径。
    本模块所有 pymilvus 调用都显式传 uri，因此仅在首次导入时临时置空该变量，
    导入完成后恢复，避免影响 pydantic-settings 后续读取 .env。
    """

    if "pymilvus" in sys.modules:
        return importlib.import_module("pymilvus")
    previous = os.environ.get("MILVUS_URI")
    os.environ["MILVUS_URI"] = ""
    try:
        return importlib.import_module("pymilvus")
    finally:
        if previous is None:
            os.environ.pop("MILVUS_URI", None)
        else:
            os.environ["MILVUS_URI"] = previous

