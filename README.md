# Aurora Ops · IT 运维智能工单 Agent

> 一个把**工单受理 → 知识库检索 → 历史工单复用 → AI 分析 → 多轮对话**串成闭环的 IT 运维工作台。

![工作台](frontend/docs/screenshots/dashboard.png)

后端基于 FastAPI + LangGraph，手写工具执行节点而不是套用 `create_react_agent`；知识库采用 Milvus Lite + Ollama Embedding 的轻量 RAG；前端使用 Vue 3 + Vite + TypeScript + Pinia + Element Plus，提供桌面端与移动端适配的工作台。

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.169-009688?logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3.5-42B883?logo=vue.js&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1.3-1C3C3C)
![Milvus Lite](https://img.shields.io/badge/Milvus-Lite-00A1EA)
![MySQL](https://img.shields.io/badge/MySQL-8.0-4479A1?logo=mysql&logoColor=white)

## 功能

- **工单全流程**：新建、编辑、筛选、分页、指派、开始处理、填写解决方案并解决、重新打开、关闭、软删除，以及状态流转时间线。
- **AI 工单分析**：异步任务提交与轮询，输出故障类型/优先级建议、综合分析、可能原因、排查步骤，并附知识库与历史工单引用；检索异常时降级返回 warning，不阻断分析。
- **运维知识库**：支持文本与 `.md/.txt/.pdf` 入库，按 800/100 切块并保留页码，写入 Milvus Lite；支持索引进度、重建索引、删除文档并同步清理向量与文件。
- **AI 助手**：基于 LangGraph 的四节点 Agent，工具可查知识库、当前工单和历史已解决工单；SSE 流式输出 token、工具调用、工具结果与引用来源，支持停止生成、断线保存 `partial`、历史会话恢复。
- **权限与安全**：JWT + RBAC（admin 14 项 / 普通用户 5 项权限），工具按当前登录用户重新鉴权，工单资源归属在服务层二次校验；不信任模型传入的 `ticket_id`。
- **可观测性**：请求级 `request_id`、状态码与耗时日志，工具调用记录 `elapsed_ms`、token 数与 warning，异常统一映射错误码。

## 界面预览

| 登录 | 工单中心 |
| --- | --- |
| ![登录](frontend/docs/screenshots/login.png) | ![工单中心](frontend/docs/screenshots/tickets.png) |

| 工单详情与 AI 分析 | 运维知识库 |
| --- | --- |
| ![工单分析](frontend/docs/screenshots/ticket-analysis.png) | ![知识库](frontend/docs/screenshots/knowledge.png) |

| AI 助手 | 移动端 |
| --- | --- |
| ![AI 助手](frontend/docs/screenshots/assistant.png) | ![移动端](frontend/docs/screenshots/mobile-assistant.png) |

> 预览图使用受控示例数据生成，用于展示有数据时的界面形态；实际运行时会实时请求后端接口。

## 技术架构

| 层 | 技术 |
| --- | --- |
| 前端 | Vue 3.5、Vite 8、TypeScript 5.9、Pinia 3、Vue Router 4、Element Plus 2.14、Axios |
| 后端 | Python 3.12、FastAPI 0.169、Pydantic 2、SQLAlchemy 2.1（异步）、Alembic |
| Agent | LangChain 1.7、LangGraph 1.3，手写 `StateGraph` 与工具执行节点 |
| RAG | Milvus Lite 3.2、pymilvus 3.0、Ollama `qwen3-embedding`、800/100 切块、Top-5 + 0.65 阈值 |
| 数据 | MySQL 8、异步 aiomysql、MySQL 任务表 `FOR UPDATE SKIP LOCKED` |
| 通信 | REST + SSE（`fetch + ReadableStream`，JWT 放 Header，不放 URL） |

```mermaid
flowchart LR
    B[Browser] --> F[Vue 3 工作台]
    F -->|REST / SSE| A[FastAPI]
    A --> DB[(MySQL 8)]
    A --> MV[(Milvus Lite)]
    A --> OE[Ollama Embedding]
    A --> LLM[OpenAI 兼容对话模型]
    A --> W[异步分析 Worker]
    W --> DB
    W --> MV
    W --> LLM
```

## 快速开始

### 环境要求

- Windows 10/11（一键脚本按 Windows 编写）
- Python 3.12
- Node.js 20.19+ 或 22.12+，npm 可用
- MySQL 8
- Ollama（本地 Embedding，默认模型 `qwen3-embedding:0.6b`）
- 一个 OpenAI 兼容的对话模型 API（也可接本地兼容服务）

### 方式一：Windows 一键启动

```powershell
# 首次运行或数据库结构未初始化时
powershell -ExecutionPolicy Bypass -File .\start-dev.ps1 -Migrate

# 日常启动
powershell -ExecutionPolicy Bypass -File .\start-dev.ps1
```

脚本会按依赖顺序拉起：

| 服务 | 地址 |
| --- | --- |
| MySQL 8（隔离实例） | `127.0.0.1:3307` |
| Ollama Embedding | `127.0.0.1:11434` |
| FastAPI 后端 | <http://127.0.0.1:8000> |
| Vite 前端 | <http://127.0.0.1:5173> |

全部就绪后会自动打开前端页面。停止由脚本启动的服务：

```powershell
.\start-dev.ps1 -Stop
```

> 脚本默认读取 `C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe`，并优先使用 `E:\Development\ollama.exe`。安装路径不同时请改脚本顶部变量，或按下面的手动方式启动。

### 方式二：手动启动

**1. 准备 MySQL 与配置**

创建业务库和测试库后，复制后端环境变量模板：

```powershell
cd backend
Copy-Item .env.example .env
```

至少填写：

- `MYSQL_URL`
- `JWT_SECRET`（32 字符以上）
- `CHAT_BASE_URL`、`CHAT_API_KEY`、`CHAT_MODEL`
- `EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL`、`EMBEDDING_DIM`
- `MILVUS_URI`、`MILVUS_COLLECTION`、`UPLOAD_DIR`

本地开发建议保持 `MILVUS_URI=../data/milvus/ticket_agent.db`，Milvus Lite 会把该路径当作数据目录。

**2. 安装后端依赖并建表**

```powershell
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt

$env:PYTHONPATH = (Get-Location).Path
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m app.cli create-admin --username admin
```

**3. 启动后端**

```powershell
cd backend
$env:PYTHONPATH = (Get-Location).Path
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- Swagger：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/health>

**4. 启动前端**

```powershell
cd frontend
npm install
npm run dev
```

打开 <http://127.0.0.1:5173>。Vite 会把 `/api` 与 `/health` 代理到 `http://127.0.0.1:8000`，本地开发无需额外配置 CORS。

## 目录结构

```text
.
├── backend/                  # FastAPI 后端
│   ├── app/
│   │   ├── agent/            # LangGraph 状态图、工具与提示词
│   │   ├── rag/              # 解析、切块、Embedding、Milvus、检索
│   │   ├── api/              # auth / tickets / knowledge / chat
│   │   ├── services/         # 业务服务
│   │   ├── workers/          # 异步分析任务 worker
│   │   └── core/             # 配置、响应体、异常、日志、安全
│   ├── alembic/              # 数据库迁移
│   └── tests/                # 单元测试 + 集成测试
├── frontend/                 # Vue 3 工作台
│   ├── src/                  # api / components / views / stores / router
│   └── docs/screenshots/     # 界面预览图
├── data/
│   ├── knowledge/            # 14 篇运维知识文档
│   └── seed/                 # 知识库元数据
├── docs/                     # API、数据库、Agent 流程文档
├── start-dev.ps1             # Windows 一键启动脚本
└── start-dev.bat             # 双击启动入口
```

## 关键实现

### Agent：四节点工具循环

```text
START → load_history → plan
                         ├─ 有工具调用且轮数 < 3 → execute_tools → plan
                         ├─ 无需工具             → finalize_answer → END
                         └─ 第 3 轮工具执行完     → finalize_answer → END
```

- `load_history` 只加载最近 `HISTORY_LIMIT` 条用户消息与已完成的助手消息。
- `plan` 通过 `bind_tools` 只决定是否调用工具，不向客户端流式输出。
- `execute_tools` 手写执行节点：工具白名单、Pydantic 参数校验、同名同参去重、10s 超时、结果截断 6000 字；失败以结构化 `ToolMessage` 回灌模型。
- `finalize_answer` 先发 `sources`，再逐 token 流式生成最终回答；最多 3 轮，避免无限工具循环。

### RAG：先检索，再回 MySQL 复核

- 14 篇运维文档按 800/100 切块，写入 Milvus Lite 并保留页码。
- 检索 `top_k=5`、阈值 `0.65`，按故障类型过滤。
- 检索结果回 MySQL 校验文档与分块仍为 `indexed`，再回带文档、片段与页码，避免向量库与业务库不一致。

### 异步与流式

- SSE 事件：`tool_call → tool_result → sources → token* → done`，带 `: ping` 心跳。
- 客户端断开时保存已生成内容为 `partial`，不丢半截回答。
- 工单分析任务写入 `analysis_tasks`，worker 用 `FOR UPDATE SKIP LOCKED` 抢占，带心跳、超时回收与最大尝试次数。

### 权限与统一响应

- JWT 只携带用户 ID，角色权限每次请求从数据库读取。
- 工单只有软删除；知识库文档删除才做物理清理并同步 Milvus 与磁盘。
- 所有 REST 接口返回 `ApiResponse { code, message, data }`；SSE 不包装。

## 测试与验收

后端测试使用真实 MySQL 8 + Milvus Lite，模型与 Embedding 使用确定性替身，不访问外网：

```powershell
cd backend
$env:PYTHONPATH = (Get-Location).Path
.venv\Scripts\python.exe -m pytest -q
```

当前记录为 **38 passed**。前端：

```powershell
cd frontend
npm run typecheck
npm run build
```

> 仓库不包含 `backend/.env`。真实模型与 Embedding 的在线推理需要自行配置 Key；未配置时 AI 相关链路无法完成真实调用属于预期行为。

## 文档

- [后端说明](backend/README.md)：配置、建表、接口、测试与已知边界
- [前端说明](frontend/README.md)：页面功能、设计系统、SSE 与部署
- [API 文档](docs/api.md)
- [数据库设计](docs/database.md)
- [Agent 与 RAG 流程](docs/agent-flow.md)
- [项目开发文档](IT运维智能工单Agent项目开发文档.md)

## 安全说明

- `.env`、`.venv`、`node_modules`、`dist`、`.idea`、运行时数据与 Milvus 数据均已在 `.gitignore` 中排除。
- 请勿把真实 API Key、数据库密码或 JWT Secret 提交到仓库。
- 文档中的本地开发管理员账号仅用于本机调试，部署前必须修改密码与密钥。

## License

当前仓库未附带开源许可证。如需对外开源，请补充 `LICENSE` 并确认依赖许可证兼容性。
