# IT 运维智能工单 Agent 后端

基于 FastAPI 的单体后端：JWT 登录与 RBAC、工单状态机、知识库 RAG、异步工单分析、手写 LangGraph StateGraph 工具 Agent、多轮对话、SSE 流式输出与历史持久化。

## 技术栈

| 组件 | 版本 |
| --- | --- |
| Python | 3.12 |
| FastAPI / Uvicorn | 0.169.0 / 0.58.0 |
| Pydantic / pydantic-settings | 2.14.4 / 2.16.4 |
| SQLAlchemy 异步 / aiomysql / Alembic | 2.1.10 / 0.3.2 / 1.20.1 |
| MySQL | 8.x |
| pymilvus / milvus-lite | 3.0.7 / 3.2.2 |
| langchain / langchain-core / langchain-openai | 1.7.1 / 1.9.7 / 1.8.11 |
| langchain-text-splitters / langgraph | 1.2.0 / 1.3.6 |
| 密码哈希 / JWT | pwdlib[bcrypt] 0.4.2 / python-jose 3.5.0 |

`requirements-lock.txt` 是当前虚拟环境的完整锁定结果；`requirements-dev.txt` 额外安装测试依赖。

## 项目结构

```text
backend/
├── app/
│   ├── main.py                 # create_app、lifespan、CORS、中间件
│   ├── cli.py                  # 创建管理员、同步 RBAC
│   ├── core/                   # 配置、ApiResponse、异常、日志、安全
│   ├── db/                     # 声明式 Base、异步引擎与会话
│   ├── models/                 # 13 张表的 SQLAlchemy 2.1 模型
│   ├── schemas/                # Pydantic 2 请求/响应模型
│   ├── api/                    # auth/tickets/knowledge/chat/health 路由
│   ├── services/               # 认证、工单、知识库、分析、对话、历史检索
│   ├── rag/                    # 文件解析、切分、Embedding、Milvus、检索、索引状态机
│   ├── agent/                  # StateGraph、状态、工具、手写工具执行节点
│   ├── ai/                     # ChatOpenAI 工厂、模型异常映射
│   └── workers/                # MySQL 任务表轮询 worker、心跳、任务恢复
├── alembic/                    # 异步迁移环境与初始迁移
├── tests/                      # 单元测试 + 真实 MySQL/Milvus Lite 集成测试
├── requirements.txt
├── requirements-dev.txt
├── requirements-lock.txt
├── alembic.ini
└── .env.example
```

## 快速启动

### 1. MySQL 8

创建业务库、测试库和账号（开发示例）：

```sql
CREATE DATABASE ticket_agent CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE ticket_agent_test CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'ticket_app'@'%' IDENTIFIED BY 'change-me';
GRANT ALL PRIVILEGES ON ticket_agent.* TO 'ticket_app'@'%';
GRANT ALL PRIVILEGES ON ticket_agent_test.* TO 'ticket_app'@'%';
FLUSH PRIVILEGES;
```

当前工作区的 `.env` 是本地开发配置，指向 3307 上的隔离 MySQL 8.0.45 实例（不是 Windows 的 MySQL80 服务）。若你的 MySQL 在 3306，请修改 `MYSQL_URL`。

### 2. Python 3.12 虚拟环境

```powershell
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
```

没有 uv 时，用 Python 3.12 的 `python -m venv .venv` 后执行 `pip install -r requirements-dev.txt` 亦可。若本机访问 `files.pythonhosted.org` 不稳定，可临时加 `--default-index https://mirrors.aliyun.com/pypi/simple/`。

### 3. 配置

```powershell
Copy-Item .env.example .env
```

必填配置缺失或非法时应用在导入/启动阶段直接失败：

- `APP_ENV`、`MYSQL_URL`、`JWT_SECRET`（至少 32 字符）
- `CHAT_BASE_URL`、`CHAT_API_KEY`、`CHAT_MODEL`
- `EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL`、`EMBEDDING_DIM`
- `MILVUS_URI`、`MILVUS_COLLECTION`、`UPLOAD_DIR`
- 可选 `CORS_ORIGINS`：逗号分隔或 JSON 数组，禁止 `*`；为空表示不放行跨域

本地开发推荐：

```env
MILVUS_URI=../data/milvus/ticket_agent.db
MILVUS_INDEX_TYPE=HNSW
```

`.db` 路径在 Milvus Lite 3.2.2 中是数据目录而不是单文件。Milvus Lite 只适合本地开发，同一数据目录只允许一个进程，写入需串行；生产请把 `MILVUS_URI` 改为远程 `http(s)://` 地址并配置 `MILVUS_TOKEN`。

> pymilvus 3.0 在导入时会读取进程环境的 `MILVUS_URI` 并解析为远程 URI。本项目通过 `app/rag/_pymilvus.py` 在首次导入时隔离该变量，所有客户端调用都显式传 URI，因而 `.env` 仍可安全使用本地文件路径。`pymilvus` 固定为 3.0.7：官方安全公告指出 3.0.6 含恶意代码。

### 4. 建表、角色与管理员

```powershell
$env:PYTHONPATH = (Get-Location).Path
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m app.cli create-admin --username admin
```

`create-admin` 不传 `--password` 时交互输入密码。初始迁移会写入 `admin`、`user` 两个内置角色及权限；`seed-rbac` 可幂等重新同步。

本工作区已经创建开发管理员 `admin / Admin@123456`（仅本地开发使用）。

### 5. 启动

```powershell
cd backend
$env:PYTHONPATH = (Get-Location).Path
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`WORKER_ENABLED=true` 时，应用进程内的异步 worker 会处理工单分析任务；多个实例可通过 MySQL `FOR UPDATE SKIP LOCKED` 竞争领取。Milvus Lite 单进程限制下不要同时起多个后端进程访问同一个数据目录。

Swagger：<http://127.0.0.1:8000/docs>；存活检查：`GET /health`。

## 测试

测试使用**真实 MySQL 8 + 真实 Milvus Lite**，模型与 Embedding 使用确定性替身，不访问外网。测试会清理测试库中的业务表，**不要指向生产库**。

```powershell
cd backend
$env:PYTHONPATH = (Get-Location).Path
$env:TEST_MYSQL_URL = "mysql+aiomysql://ticket_app:ticket_dev_password_2026@127.0.0.1:3307/ticket_agent_test?charset=utf8mb4"
.venv\Scripts\python.exe -m pytest -q
```

不设置 `TEST_MYSQL_URL` 时，测试会把 `MYSQL_URL` 的库名追加 `_test` 后使用。`tests/api/test_chat_disconnect.py` 验证 SSE 断连后的 `partial` 持久化。

本次交付实测：**38 passed**。

## API 与错误码

- 所有 REST 接口返回 `ApiResponse {code, message, data}`；SSE 不包装。
- 分页数据在 `data` 内：`{list, total, page, page_size}`；`page_size` 超过 100 按 100 处理。
- 详细接口见 [docs/api.md](../docs/api.md)，数据库字段与索引见 [docs/database.md](../docs/database.md)，Agent 状态图与调用链见 [docs/agent-flow.md](../docs/agent-flow.md)。
- 错误码：1xxx 参数、2xxx 鉴权、3xxx 资源、4xxx 业务、5xxx AI/检索/外部服务；9xxx 仅作未分类内部错误兜底。
- HTTP 约定：401 用于 2001/2002/2005，403 用于 2003/2004，404 用于 3001，500 用于 9000；其余业务错误返回 HTTP 200 + body.code（包括 5xxx）。

### SSE 前端调用

浏览器原生 `EventSource` 不能携带 `Authorization`，前端必须用 `fetch + ReadableStream`，**不要把 JWT 放进 URL**：

```js
const response = await fetch(`/api/chat/sessions/${conversationId}/stream`, {
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
    "Authorization": `Bearer ${accessToken}`,
  },
  body: JSON.stringify({ content: userInput }),
});
if (!response.ok) throw new Error(await response.text());

const reader = response.body.getReader();
const decoder = new TextDecoder();
let buffer = "";
while (true) {
  const { value, done } = await reader.read();
  if (done) break;
  buffer += decoder.decode(value, { stream: true });
  const frames = buffer.split("\n\n");
  buffer = frames.pop() ?? "";
  for (const frame of frames) {
    const event = /^event: (.+)$/m.exec(frame)?.[1];
    const dataLine = /^data: (.+)$/m.exec(frame)?.[1];
    if (event && dataLine) handleSseEvent(event, JSON.parse(dataLine));
  }
}
```

事件：`tool_call`、`tool_result`、`sources`、`token`、`error`、`done`。`error` 后一定跟 `done`；客户端断连时服务端保存已生成内容为 `partial`。心跳注释 `: ping` 用于保活，前端应忽略未知事件/注释。

## 工程约束落地

- **RBAC**：JWT 只带用户 ID；角色权限每次请求从数据库读取，资源归属在 service/tool 内再次校验。
- **软删除**：工单只有 `PATCH /api/tickets/{id}/delete`，无物理 `DELETE` 路由；知识库文档才做物理清理并同步 Milvus/磁盘。
- **模型调用与事务隔离**：分析任务先短事务领取/读快照，再调用模型；对话中 `load_history`、工具、最终回答各自使用短会话，模型调用期间不持有数据库事务。
- **Milvus 一致性**：文档先写库再切分/Embedding；写入成功后在一个事务内替换 chunks 并置 `indexed`；检索结果必须经过 MySQL 复核；删除和 reindex 按 `document_id` 过滤批量删除旧向量，失败置 `failed` 并返回明确错误码。
- **降级**：模型超时 5001、模型错误 5007、输出非法 5002、Embedding 失败 5006、Milvus 不可用 5005、工具失败/超权/重复 5004 或 2003；分析检索失败时仍产出去知识库降级结果，聊天工具失败以结构化 ToolMessage 回传模型。
- **Agent**：不使用 `create_react_agent`/`AgentExecutor`；“规划器”只决定工具调用，“最终回答”独立流式生成，保证 `tool_call → tool_result → sources → token` 顺序。
- **兼容性**：不使用 LangChain 0.x Agent/切分导入；文本切分从 `langchain_text_splitters` 导入；未启用 LangGraph checkpointer，MySQL 消息表是唯一历史来源。

## 验收自查结果

| 阶段 | 验收结果 |
| --- | --- |
| 1 骨架/配置/响应 | 精确版本安装成功；缺必填配置单测失败即报错；健康检查、统一错误、请求 ID、CORS 测试通过 |
| 2 数据库/RBAC | 初始迁移建 13 张表；测试库 `downgrade base`（仅剩 alembic_version）后再 `upgrade head` 成功；内置 14 个权限、admin=14/user=5 权限；CLI 管理员可用 |
| 3 认证/RBAC | 错误密码、缺失/伪造 token、过期 2002、禁用 2004、注销撤销 2005、普通用户越权 2003 全部通过 |
| 4 工单 | 创建/列表分页筛选/归属隔离/指派/状态机/解决方案必填/关闭不可变/软删除/状态日志全部通过；无物理 DELETE |
| 5 知识库 | 文本、TXT、PDF 入库；Embedding+Milvus；重复 3002；类型 1002/大小 1003/解析 1004；旧向量清理；删除同步 DB/chunks/Milvus/磁盘；reindex 向量替换；检索阈值 |
| 6 异步分析 | 任务去重与轮询；worker done/failed；5002 非法 JSON 不覆盖旧结果；5001 超时；Milvus 故障降级但任务完成并给出 5005 warning |
| 7 对话/SSE | 无工具与三工具路径；当前用户工具鉴权；SSE 事件顺序、工具失败 warning、最多 3 轮与重复调用拦截、最终回答失败 `error → done(partial)`、历史分页、会话归属/管理员审计/级联删除、断连 partial 持久化 |
| 8 文档/回归 | 38 个测试全通过；README、API/数据库/Agent 文档齐备；requirements-lock 生成 |

### 已知边界

- 本交付是后端；Vue 前端位于 [`../frontend`](../frontend)，启动方式与功能说明见 [`../frontend/README.md`](../frontend/README.md)。
- 未接入真实大模型账号做在线推理验收（当前 `.env` 是占位 Key）；模型相关降级通过确定性替身验证。接入真实 Key 后可直接切换到 OpenAI 兼容接口。
- Milvus Lite 仅用于本地/测试；远程 Milvus 的 HNSW 路径代码一致但未在本机联网验证。
- 未实现刷新 token、登录限流、角色 CRUD、知识库直连搜索接口与单独 worker 进程；当前 worker 随 FastAPI 进程启动，`WORKER_ENABLED=false` 时暂停消费。
- HTTP 业务错误沿用设计稿“200 + code”约定；`/docs`、`/openapi.json`、SSE 不属于 `ApiResponse` 业务响应。
