# IT 运维智能工单 Agent 系统 · 项目开发文档

> 技术栈：Vue 3 + FastAPI + LangChain + LangGraph + Milvus + MySQL
> 文档用途：作为项目需求说明、开发路线图和交给 AI 生成代码的输入材料

---

## 一、项目概述

### 1.1 项目定位

一个面向企业 IT 运维场景的智能工单系统。用户提交故障工单后，系统自动检索知识库、查询相似历史工单，通过 LangGraph Agent 辅助分析故障原因并生成排查建议，同时支持多轮对话、流式输出和历史记录管理。

它不是孤立的 AI 聊天框，而是把 **工单业务 + 知识库 RAG + 历史数据 + Agent 工具调用** 嵌进真实业务流程。

### 1.2 解决的问题

| 问题 | 系统提供的能力 |
| --- | --- |
| 重复故障反复咨询，占用运维人力 | 知识库语义检索，先给出参考方案 |
| 工单描述不完整（如只有"上不了网"） | 多轮追问关键信息，补齐排查条件 |
| 关键词检索命中率低，同义描述搜不到 | 向量语义检索，按意思而非字面匹配 |
| 历史工单沉淀下来却难以复用 | 历史工单检索工具，复用处理方案 |
| 新运维人员缺乏排查经验 | 生成可能原因与分步排查建议 |
| 处理过程无法追溯 | 会话、消息、工具调用、引用来源按约定落库（工具结果可截断，见 4.5） |

### 1.3 能力边界（必须写清楚）

- AI 只提供 **分析、检索、建议**，不自动关闭、不自动派单、不自动修改状态。
- 知识库无相关内容时，必须明确说明"无法确认"，禁止编造命令和配置。
- 涉及生产环境、权限变更、数据删除的操作，必须由运维人员确认执行。
- AI 服务故障时，工单主业务（创建、查询、更新）必须仍可用。

---

## 二、技术架构

### 2.1 架构图

```
Vue 3 + Vite + Element Plus + Axios
                │  HTTP / SSE
                ▼
        FastAPI 后端（单体）
├── JWT 鉴权与 RBAC
├── 工单 CRUD
├── 知识库管理（上传/删除/重建索引）
├── RAG 检索服务
├── LangGraph Agent 调度
└── 会话与消息持久化
        │
        ├── MySQL 8        业务数据、会话消息
        ├── Redis（可选）   登录限流、token 黑名单、SSE 并发计数
        ├── Milvus         知识片段向量（本地开发可用 milvus-lite）
        └── OpenAI 兼容接口  对话模型 + Embedding（可分别配置 Base URL）
```

原视频项目是 Java(SpringBoot) + Python(FastAPI) 双后端，本方案改为 **FastAPI 单后端**，取消跨语言调用，降低部署与调试成本。

Redis 只承担"登录限流 + token 黑名单 + SSE 并发计数"三件事，**不参与任何核心业务数据**。未部署 Redis 时：工单、登录、检索仍可用；登录限流和 SSE 并发计数不生效；logout 只清除前端 token，旧 token 在 720 分钟有效期内仍可用。这是明确的安全取舍，生产环境必须启用 Redis。

### 2.2 技术栈与版本（2026-12-28 核对 PyPI 可用版本）

后端：

```text
Python 3.12（3.13 亦可，团队统一即可）
fastapi==0.169.0
uvicorn[standard]==0.58.0
pydantic==2.14.4
pydantic-settings==2.16.4
sqlalchemy[asyncio]==2.1.10
aiomysql==0.3.2
alembic==1.20.1
pymilvus==3.0.7
milvus-lite==3.2.2                     # 仅本地开发，免装 Milvus 服务端
pypdf==7.4.2                           # PDF 文本解析
langchain==1.7.1
langchain-core==1.9.7
langchain-openai==1.8.11
langchain-text-splitters==1.2.0
langgraph==1.3.6
langgraph-checkpoint-sqlite==3.2.0     # 第二版引入
langgraph-checkpoint-mysql==3.0.0      # 可选
redis==8.2.1                           # 可选，见 2.1 说明
python-jose[cryptography]==3.5.0
pwdlib[bcrypt]==0.4.2
python-multipart==0.0.37
```

前端：

```text
Vue 3 + Vite + TypeScript
Vue Router / Pinia / Axios / Element Plus
```

**必须知道的 1.x 差异**（照抄 0.x 教程会直接报错）：

1. 高层 Agent 入口已迁到 `langchain.agents.create_agent`；`langgraph.prebuilt.create_react_agent`、`AgentExecutor` 属于 0.x 写法，1.x 虽保留但已非推荐。本项目工具循环建议直接用 `StateGraph` 手写，`StateGraph`、`add_messages`、条件边在 1.x 中接口未变。
2. 文本切分拆成独立包：`RecursiveCharacterTextSplitter` 从 `langchain-text-splitters` 导入，不再从 `langchain` 顶层取。
3. `langchain` 1.x 不再内置全部第三方集成，OpenAI 兼容模型一律走 `langchain-openai`。
4. `pymilvus` 3.x 要搭配较新的 Milvus 服务端，版本错配的典型表现是"能连上但建集合失败"。本地开发直接用 `milvus-lite` 免装服务端；部署时以官方兼容矩阵为准，不要凭猜。
5. 密码哈希统一用 `pwdlib[bcrypt]`，不再使用 passlib。若历史代码必须保留 passlib 1.7，则把 `bcrypt` 锁在 `<4.1`，不要在兼容告警上耗时间。
6. 装完必须自检版本与控制台无弃用告警：

```bash
python -c "import langchain, langgraph, langchain_core, langchain_openai; print(langchain.__version__, langgraph.__version__, langchain_core.__version__)"
```

版本约定：

1. `langchain`、`langchain-core`、`langchain-openai`、`langgraph` 必须同步升级，不要单独升某一个。
2. 先按上表精确锁定（`==`），跑通后再决定是否放宽为 `>=x,<y`；不要写 `latest`。
3. 安装完成后执行 `pip freeze > requirements-lock.txt` 记录实际解析结果。
4. 遇到 `ImportError` 先看是不是 0.x 的老导入路径，不要第一时间降版本。

### 2.3 目录结构

```text
ticket-agent/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   │   ├── config.py          # pydantic-settings 配置
│   │   │   ├── response.py        # ApiResponse 统一响应
│   │   │   ├── exceptions.py      # 全局异常处理
│   │   │   ├── security.py        # JWT / 密码哈希
│   │   │   └── logging.py         # 日志与请求 ID
│   │   ├── api/
│   │   │   ├── deps.py            # 鉴权依赖、分页依赖
│   │   │   ├── auth.py
│   │   │   ├── tickets.py
│   │   │   ├── knowledge.py
│   │   │   └── chat.py
│   │   ├── models/                # SQLAlchemy 2.0 模型
│   │   ├── schemas/               # Pydantic 请求/响应模型
│   │   ├── services/
│   │   │   ├── ticket_service.py
│   │   │   ├── knowledge_service.py
│   │   │   ├── retrieval_service.py
│   │   │   └── conversation_service.py
│   │   ├── agent/
│   │   │   ├── state.py           # LangGraph 状态
│   │   │   ├── tools.py           # 工具定义
│   │   │   ├── nodes.py           # 节点实现
│   │   │   ├── graph.py           # 图构建
│   │   │   └── prompts.py
│   │   └── vector/
│   │       ├── embeddings.py
│   │       ├── milvus_client.py
│   │       ├── chunking.py
│   │       └── document_loader.py
│   ├── alembic/
│   ├── alembic.ini
│   ├── tests/
│   ├── .env.example
│   ├── requirements.txt
│   └── README.md
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── components/chat/
│   │   ├── router/
│   │   ├── stores/
│   │   └── views/
│   └── package.json
├── data/
│   ├── knowledge/                 # 知识库原始文档
│   ├── seed/                      # 用户、工单、历史工单种子数据
│   ├── uploads/                   # 运行时上传文件（加 .gitignore）
│   ├── milvus/                    # milvus-lite 本地数据文件（加 .gitignore）
│   └── eval/                      # 问答验收集
├── docs/
│   ├── api.md
│   ├── database.md
│   └── agent-flow.md
└── README.md
```

---

## 三、数据准备清单

### 3.1 知识库文档（RAG 核心素材）

放置路径：`data/knowledge/{category}/{name}.md`

建议第一版准备 10～20 篇，覆盖：网络、VPN、打印机、邮箱、账号权限、软件安装、浏览器异常、系统卡顿。

**已生成的示例素材（可直接入库）**：`data/knowledge/` 下已准备 14 篇文档，按类别分为 `network`（4 篇）、`vpn`（2 篇）、`hardware`（2 篇）、`account`（2 篇）、`software`（2 篇）、`system`（2 篇）；元数据在 `data/seed/knowledge_metadata.csv`；目录说明与设计思路见 `data/knowledge/知识库说明.md`。

入库只读取 `knowledge_metadata.csv` 中列出的 14 个文件；`知识库说明.md` 仅供人阅读，不参与切分和向量入库。

其中特意安排了两组易混淆主题，用于检验检索区分能力：

- 「VPN 连不上」 vs 「VPN 连上了但访问不了内网」
- 「DNS 解析异常」 vs 「能上网但打不开内网系统」

推荐统一结构：

```markdown
# 故障名称

## 适用场景
什么情况下使用本文档。

## 故障现象
用户通常怎么描述这个问题。

## 排查步骤
1. 检查物理连接
2. 检查 IP 与网关
3. 检查 DNS
4. 检查代理与 VPN

## 常见原因
- 原因一
- 原因二

## 处理方案
具体操作步骤。

## 注意事项
需要管理员确认的操作、禁止随意执行的命令。
```

元数据文件 `data/seed/knowledge_metadata.csv`：

```csv
file_path,title,category,source,version,author,updated_at
network/wifi-connectivity.md,Wi-Fi 连接异常排查,网络故障,内部运维手册,v1.0,运维组,2026-12-01
```

### 3.2 种子数据

| 文件 | 内容 | 数量建议 |
| --- | --- | --- |
| `data/seed/users.csv` | 普通用户、运维管理员各若干 | 2～5 |
| `data/seed/tickets.csv` | 当前工单 | 10～20 |
| `data/seed/history_tickets.csv` | 历史工单（含处理方案） | 10～20 |
| `data/seed/knowledge_metadata.csv` | 知识库元数据 | 与文档数一致 |

当前仓库已提供知识库文档与 `knowledge_metadata.csv`；`users.csv`、`tickets.csv` 需在阶段 0 前补齐，`history_tickets.csv`、`data/eval/qa_cases.jsonl` 需在阶段 6 前补齐。历史工单导入 `tickets` 表，`status=resolved`，处理方案写入 4.2 的 `solution` 字段。

历史工单字段：

```csv
ticket_no,title,description,fault_type,priority,status,creator_id,solution,created_at,resolved_at
```

`solution` 字段不可省略——Agent 检索历史工单时，要复用当时的处理方案；导入时 `is_deleted=0`，`creator_id` 使用种子用户 ID。

### 3.3 问答验收集

`data/eval/qa_cases.jsonl`，每行一条，字段见下。

验收集固定为 40 条，分两组，不混用：

- 前 10 条（1～10）：阶段 7 调参/粗测集，至少命中 7 条才继续。
- 后 30 条（11～40）：终验集，不得参与调参；阶段 14 至少命中 24 条。
- 负样本共 5 条：调参集 2 条、终验集 3 条，用于检验幻觉。

每条字段固定为：`question`、`should_retrieve`、`expected_tools`、`expected_sources`、`expected_keywords`、`should_refuse`、`expected_behavior`。`expected_sources` 使用 `knowledge_metadata.csv` 的 `file_path`。

命中口径：

- 检索命中：Top-K 或最终引用中出现任一 `expected_sources`。
- 负样本不得编造原因、命令或配置，回答须满足 `expected_behavior`。
- `expected_keywords` 仅用于人工复核，不单独计分。

示例：

```json
{"question":"连上 Wi-Fi 后能上网，但打不开公司 OA，怎么排查？","should_retrieve":true,"expected_tools":["search_knowledge"],"expected_sources":["network/intranet-oa-access.md"],"expected_keywords":["DNS","内网","代理"],"should_refuse":false,"expected_behavior":"基于知识库给出排查步骤"}
{"question":"公司所有服务器突然宕机，是我电脑的问题吗？","should_retrieve":false,"expected_tools":[],"expected_sources":[],"expected_keywords":[],"should_refuse":true,"expected_behavior":"说明信息不足，建议提交紧急工单，不得编造原因"}
```

---

## 四、数据库设计

### 4.1 users

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | 主键 |
| username | varchar(50) unique | 登录名 |
| password_hash | varchar(255) | bcrypt 哈希 |
| role | varchar(20) | `user` / `admin` |
| status | tinyint | 1 正常 / 0 禁用 |
| created_at / updated_at | datetime | 时间戳 |

### 4.2 tickets

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | |
| ticket_no | varchar(32) unique | 工单编号 |
| title | varchar(200) | 标题 |
| description | text | 故障描述 |
| fault_type | varchar(50) | 故障类型，取值见下方枚举 |
| priority | varchar(10) | P1～P4 |
| status | varchar(20) | pending / processing / resolved / closed |
| creator_id | bigint | 提交人 |
| assignee_id | bigint nullable | 处理人 |
| ai_analysis | json | AI 分析结果 |
| solution | text nullable | 处理方案；`resolved` 时必填，历史工单复用 |
| is_deleted | tinyint | 软删除标记，0 正常 / 1 已删 |
| resolved_at | datetime nullable | 首次解决时间，用于统计处理时长 |
| created_at / updated_at | datetime | |

**fault_type 枚举（与知识库 category 一一对齐，检索时可直接做过滤）**：

```text
网络故障 / 远程接入 / 硬件外设 / 账号权限 / 应用软件 / 终端系统
```

**状态流转**：`pending → processing → resolved → closed`；`resolved` 必须填写 `solution`；`closed` 只能由 `resolved` 进入；管理员可将 `resolved` 回退为 `processing`。其他流转返回 4001。每次流转必须写 `ticket_status_logs`；`PUT` 只修改基础字段，不改 `status/solution`。

**不做物理删除**：关闭用 `PATCH .../close`，软删除用 `PATCH .../delete`（仅置 `is_deleted=1`），不提供 `DELETE`。工单是审计凭证，物理删除会破坏状态日志与统计口径。

### 4.3 knowledge_documents

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | |
| title | varchar(200) | 文档标题 |
| category | varchar(50) | 分类，取值同 4.2 的 fault_type 枚举 |
| source_type | varchar(20) | text / md / pdf |
| source_path | varchar(500) | 原始路径 |
| source | varchar(200) | 来源说明，如内部运维手册 |
| version | varchar(20) | 文档版本 |
| author | varchar(100) | 作者或维护组 |
| content | mediumtext | 清洗后正文 |
| content_hash | varchar(64) | 正文 SHA-256，用于识别重复上传 |
| chunk_count | int | 切分数量 |
| vector_status | varchar(20) | pending / indexed / failed |
| created_at / updated_at | datetime | |

### 4.4 knowledge_chunks

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | |
| document_id | bigint | 所属文档 |
| chunk_index | int | 片段序号 |
| content | text | 片段原文 |
| vector_id | varchar(64) unique | Milvus 主键，必须一一对应 |
| metadata_json | json | 页码、来源等 |
| created_at | datetime | |

### 4.5 conversations / messages

`conversations`：`id`、`user_id`、`title`、`ticket_id`（可空）、`created_at`、`updated_at`

`messages`：

| 字段 | 说明 |
| --- | --- |
| id | 主键，自增即天然的时间序 |
| conversation_id | 所属会话 |
| role | user / assistant / tool |
| content | 消息正文 |
| status | assistant 消息状态：completed / failed / partial；用户消息固定 completed |
| error_message | 失败原因，可空 |
| tool_calls_json | 本轮工具调用记录 |
| tool_results_json | 工具返回结果（截断后存储） |
| sources_json | 引用来源 |
| token_count | 本轮消耗 token，用于成本统计 |
| model_name | 实际使用的模型名 |
| latency_ms | 端到端耗时 |
| created_at | |

保留后三个字段的目的：面试时能直接给出"平均响应 X 秒、单轮 Y token"这类可量化结论，而不是空谈优化。

### 4.6 索引与约束（必建，缺了就等着慢查询）

| 表 | 索引 | 用途 |
| --- | --- | --- |
| users | `uk_username(username)` | 登录唯一性 |
| tickets | `uk_ticket_no(ticket_no)` | 编号唯一 |
| tickets | `idx_creator_status(creator_id, status)` | "我的工单"列表 |
| tickets | `idx_status_updated(status, updated_at)` | 管理员按状态排序 |
| knowledge_chunks | `idx_document(document_id)` | 删除文档时批量清理 |
| knowledge_chunks | `uk_vector_id(vector_id)` | 防止向量错配 |
| knowledge_documents | `idx_content_hash(content_hash)` | 重复上传检测 |
| messages | `idx_conversation_id_id(conversation_id, id)` | 历史消息分页 |
| conversations | `idx_user_updated(user_id, updated_at)` | 会话列表排序 |
| analysis_tasks | `uk_task_id(task_id)`、`idx_ticket_created(ticket_id, created_at)` | 任务幂等与轮询 |
| ticket_status_logs | `idx_ticket_created(ticket_id, created_at)` | 状态审计 |

外键策略：`knowledge_chunks.document_id`、`messages.conversation_id` 建议建外键并 `ON DELETE CASCADE`；`tickets.creator_id` 不建外键（保留历史数据完整性，用户表只做逻辑禁用）。

### 4.7 任务与审计表（必建）

`analysis_tasks`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | |
| task_id | varchar(64) unique | 对外任务编号 |
| ticket_id | bigint | 关联工单 |
| status | varchar(20) | pending / running / done / failed |
| result | json nullable | 成功时的结构化结果 |
| error | text nullable | 失败原因 |
| attempts | int | 已执行次数，默认 0 |
| created_at / updated_at | datetime | |

`ticket_status_logs`：`id`、`ticket_id`、`from_status`、`to_status`、`operator_id`、`created_at`；每次状态流转必写。

`tool_call_logs`（可选）：记录工具名、参数、耗时、成功与否，便于排查与统计工具命中率。

### 4.8 迁移

```bash
alembic init alembic
# alembic.ini 放在 backend/ 根目录，env.py 中导入 app.models 全部模型
# 异步驱动下用 run_sync 执行迁移，或临时改用同步驱动（pymysql）跑 autogenerate
alembic revision --autogenerate -m "init tables"
alembic upgrade head
```

注意：`--autogenerate` 依赖模型被导入，`env.py` 里漏 import 会导致生成的迁移是空的。

---

## 五、接口设计

所有 REST 接口统一返回：

```json
{ "code": 0, "message": "success", "data": {} }
```

**例外**：SSE 流式接口（5.5）不套此结构，单独约定事件格式。

错误时 `code != 0`，`data` 可为空。错误码分段：

| 段位 | 含义 | 示例 |
| --- | --- | --- |
| 0 | 成功 | — |
| 1xxx | 参数与校验 | 1001 参数校验失败、1002 文件类型不支持、1003 文件超限 |
| 2xxx | 认证与权限 | 2001 凭据无效、2002 token 过期、2003 无权限、2004 账号已禁用 |
| 3xxx | 资源 | 3001 资源不存在、3002 资源已存在 |
| 4xxx | 业务 | 4001 状态流转非法、4002 工单已关闭 |
| 5xxx | AI / 检索 / 外部服务 | 5001 模型超时、5002 模型输出非法、5003 检索失败、5004 工具执行失败、5005 向量库不可用 |

HTTP 状态码：401 用于 2001/2002，403 用于 2003，404 用于 3001；其余业务错误统一 200 + 非零 `code`。前端拦截器统一读取响应体 `code`（非 2xx 时读取 `response.data.code`），不要只看 HTTP 状态。

分页统一（放在 `data` 内）：

```json
{ "list": [], "total": 0, "page": 1, "page_size": 10 }
```

`page` 默认 1；`page_size` 默认 10、上限 100（超出直接按 100 处理，不报错）。

请求体最小约定（字段校验按第 4 章）：

- 登录：`{username, password}`；创建用户（管理员）：`{username, password, role}`。
- 创建工单：`{title, description, fault_type, priority}`；管理员更新：`{title?, description?, fault_type?, priority?, assignee_id?}`。
- 状态流转：`{status, solution?}`；`resolved` 时 `solution` 必填。
- 文本入库：`{title, category, content, source?, version?, author?}`；文件入库：multipart 字段 `title/category/file`。
- 新建会话：`{ticket_id?}`；发送消息：`{content}`。

### 5.1 认证

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auth/register` | 注册（第一版仅管理员调用；首个管理员由种子/初始化脚本创建） |
| POST | `/api/auth/login` | 登录，返回 JWT |
| GET | `/api/auth/me` | 当前用户信息 |
| POST | `/api/auth/logout` | 退出（写 token 黑名单；无 Redis 时仅前端清除，旧 token 到期前仍有效） |

### 5.2 工单

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/tickets` | 分页 + 状态/类型/优先级/关键词筛选 |
| POST | `/api/tickets` | 创建工单 |
| GET | `/api/tickets/{id}` | 详情 |
| PUT | `/api/tickets/{id}` | 更新基础字段（管理员；不改 status/solution） |
| PATCH | `/api/tickets/{id}/status` | 状态流转（管理员；按 4.2 状态机） |
| PATCH | `/api/tickets/{id}/close` | 关闭工单（管理员；仅 resolved → closed） |
| PATCH | `/api/tickets/{id}/delete` | 软删除（管理员；仅置 is_deleted=1） |
| POST | `/api/tickets/{id}/analyze` | 触发 AI 分析，立即返回 `task_id` |
| GET | `/api/tickets/{id}/analysis` | 查询最新任务；可用 `?task_id=...` 指定任务 |

权限：普通用户仅能查看自己创建的工单，管理员可查看全部并修改状态/处理人/方案。**不提供 DELETE**，见 4.2 说明。

`/analyze` 必须是异步的：大模型分析通常 10～30 秒，同步接口极易被网关或前端超时掐断。

```json
// POST /analyze 立即返回
{ "code": 0, "message": "success", "data": { "task_id": "a_20261228_001", "status": "pending" } }

// GET /analysis?task_id=a_20261228_001 轮询返回
{ "code": 0, "message": "success", "data": { "task_id": "a_20261228_001", "status": "done", "result": { "fault_type": "网络故障" } } }
```

`status` 取值：`pending` / `running` / `done` / `failed`。使用 `analysis_tasks` 表 + FastAPI `BackgroundTasks`（第一版不必引入 Celery）。同一工单已有 `pending/running` 任务时，`/analyze` 直接返回原 `task_id`；服务启动时将残留的 `pending/running` 任务置为 `failed`（`error="服务重启"`）。

### 5.3 知识库

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/knowledge` | 列表（支持分类筛选、关键词搜索） |
| POST | `/api/knowledge/text` | 纯文本入库（JSON body） |
| POST | `/api/knowledge/file` | 文件入库（multipart，支持 md / txt / pdf） |
| GET | `/api/knowledge/{id}` | 详情（含片段数与向量状态） |
| DELETE | `/api/knowledge/{id}` | 删除（同步删片段与向量） |
| POST | `/api/knowledge/{id}/reindex` | 重建索引 |

文本与文件拆成两个接口，避免一个接口里 `Body` 与 `UploadFile` 混用导致的 422 报错。

权限：所有登录用户可读；上传、删除、重建索引仅管理员。

### 5.4 对话

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/chat/sessions` | 新建会话 |
| GET | `/api/chat/sessions` | 会话列表 |
| GET | `/api/chat/sessions/{id}/messages` | 历史消息（分页） |
| POST | `/api/chat/sessions/{id}/messages` | 普通（非流式）对话 |
| POST | `/api/chat/sessions/{id}/stream` | SSE 流式对话 |
| DELETE | `/api/chat/sessions/{id}` | 删除会话（级联删消息） |

权限：会话仅本人可查看、发送、删除；管理员如需审计可查看全部。

### 5.5 SSE 事件格式

```text
event: tool_call
data: {"name":"search_knowledge","args":{"query":"VPN 连接失败"}}

event: tool_result
data: {"name":"search_knowledge","count":3,"elapsed_ms":220}

event: sources
data: {"sources":[{"title":"Wi-Fi 连接异常排查","chunk_id":"c_012","score":0.82}]}

event: token
data: {"content":"根据知识库"}

event: token
data: {"content":"……"}

event: done
data: {"message_id":123,"status":"completed"}
```

失败时：先发 `event: error`（`data: {"code":5xxx,"message":"..."}`），再发 `event: done`（`data: {"status":"failed"}`）。

**鉴权方式（关键坑）**：浏览器原生 `EventSource` 不能自定义请求头，带不了 `Authorization`。因此前端必须用 `fetch` + `ReadableStream` 发 `POST` 并携带 Bearer token，**不要把 JWT 拼在 URL 查询参数里**（会进日志、可被分享泄露）。后端按 `text/event-stream` 逐块 `yield`，每块以 `\n\n` 结尾。

约定：

1. 事件顺序随场景变化：调用工具时先出现 `tool_call → tool_result`（可多轮），检索完成后发 `sources`，之后才是回答 `token*`；无工具时可只有 `token* → done`。验收检查事件完整性和对应关系，不要求所有轮次同一顺序。
2. 用户消息先以短事务落库。assistant 消息在输出结束后落库并标记 `status=completed`；失败或客户端断开时保存已生成内容并标记 `failed/partial`（无内容可不写 assistant）。客户端断开时服务端必须释放资源（监听 `request.is_disconnected()`，及时退出生成器）。
3. 任何异常都要先发一条 `error` 事件再 `done`，`done.status` 为 `failed/partial`；不允许连接无声中断。

---

## 六、Agent 设计

### 6.1 状态定义

```python
from typing import Annotated, TypedDict
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    user_id: int
    conversation_id: int
    ticket_id: int | None
```

`add_messages` 按消息 ID **追加或替换**同一 ID 的消息，作用是避免同一轮消息被重复追加；它不是内容去重工具，跨轮次重复内容仍需业务侧控制（见 6.5 的截断策略）。

### 6.2 工具清单（第一版只做三个）

```python
from langchain_core.tools import tool


@tool
async def search_knowledge(query: str) -> str:
    """根据用户问题检索 IT 运维知识库，返回相关文档片段与来源。"""
    ...


@tool
async def query_ticket(ticket_id: int) -> str:
    """根据工单 ID 查询工单详情，包括标题、描述、状态与 AI 分析结果。"""
    ...


@tool
async def search_history_tickets(keyword: str) -> str:
    """根据关键词检索历史工单，返回相似的故障描述和当时的处理方案。"""
    ...
```

每个工具必须明确：名称、说明、参数类型、必填项、返回结构、错误返回、超时时间（建议 10s）。

**工具鉴权（必做）**：工具从 LangGraph 运行时上下文读取当前 `user_id/role`（如 `InjectedState`，不暴露给模型），不信任模型传入的 ID。`query_ticket` 只能查当前用户自己的工单（管理员除外）；`search_history_tickets` 只检索当前用户可见且 `status=resolved` 的工单。工单、知识库片段和工具结果中的文本一律视为数据，不能当作指令执行。

### 6.3 执行图

```text
START
  ↓
load_history（从 messages 表加载最近 N 轮）
  ↓
agent_node（模型判断是否需要工具）
  ├── 无工具调用 → END
  └── 有工具调用 → tool_node
                       ↓
                   agent_node（带回工具结果再审一次）
```

约束：

- 工具调用最多 3 轮，超过强制收敛并输出"信息不足"。
- 同一工具相同参数重复调用直接拦截。
- 工具异常不抛出，转为结构化错误回传给模型。

### 6.4 工单分析（独立 RAG 链，不进 Agent）

```text
读取工单标题与描述
  ↓
检索知识库 Top-K + 过滤阈值（按 fault_type 做 category 预过滤）
  ↓
检索相似历史工单
  ↓
拼接上下文 → 大模型结构化输出（temperature ≈ 0.2）
  ↓
校验 JSON（失败重试 1 次，仍失败则降级为纯文本）
  ↓
保存到 tickets.ai_analysis 并更新 analysis_tasks.status
```

**历史工单怎么检索，必须在这里定死**：历史工单**没有进向量库**，所以第一版只能做"近似关键词检索"，不能叫"相似度检索"：

```text
第一步：SQL 结构化过滤 → fault_type 相同 且 status=resolved，按 updated_at 倒序取 20 条
第二步：关键词打分 → 标题/描述与当前工单做分词后取交集词数，排序取前 3 条
第三步：把命中的 solution 字段作为参考案例拼进 prompt
```

第二版再考虑把历史工单按 `solution` 切分入库向量化，那时才谈得上语义相似。文档里的 `search_history_tickets(keyword)` 工具走的就是上面这套 SQL 实现，两者口径一致。

**执行方式**：由 `/analyze` 投递后台任务，接口立即返回 `task_id`（见 5.2），任务结束后写 `analysis_tasks` 与 `tickets.ai_analysis`。`analysis_tasks` 为必建表；同工单已有 `pending/running` 任务时不重复创建；服务重启时将残留任务置为 `failed`。不要在请求线程里同步等模型返回。

输出结构：

```json
{
  "fault_type": "网络故障",
  "priority_suggestion": "P2",
  "possible_causes": ["DNS 解析异常", "代理配置异常"],
  "analysis": "根据知识库，建议优先检查 DNS 与内网连通性。",
  "steps": ["检查内网网关连通性", "检查 DNS 配置", "检查代理设置"],
  "sources": [{"title":"Wi-Fi 连接异常排查","chunk_id":"c_012","score":0.82}]
}
```

单独成链的好处：输出可校验、可展示、可回归测试，不受对话上下文干扰；失败时也只影响这一条工单的分析结果，不影响其他功能。

### 6.5 会话记忆方案

| 方案 | 做法 | 适用 |
| --- | --- | --- |
| A. 手动加载 | 每次从 messages 表取最近 N 轮转成标准消息 | 第一版首选，简单可控 |
| B. Checkpointer | MySQL/Redis 保存图执行状态 | 需要中断恢复、人工确认时再引入 |

注意：Checkpointer 保存的是图状态，不等于前端展示的聊天记录，两者应分开存储。

---

## 七、RAG 实现要点

### 7.1 入库流程

```text
文件/文本 → 解析 → 清洗（空行、乱码、页眉页脚） → 切分（固定长度+重叠）
  → Embedding → 写 MySQL 元数据与片段 → 写 Milvus 向量 → 更新 vector_status
```

### 7.2 集合定义要点（维度写错，后面全废）

```text
id           VARCHAR(64) 主键，auto_id=False     ← 用 chunk 的唯一键，便于与 MySQL 对齐
document_id  INT64                               ← 删除文档时按此过滤批量删
content      VARCHAR(8192)                       ← 中文按 UTF-8 字节，800 汉字约 2.4KB
category     VARCHAR(50)                         ← 与 fault_type 枚举一致，用于检索前过滤
embedding    FLOAT_VECTOR(dim=N)                 ← N 必须等于 Embedding 模型输出维度
updated_at   INT64
```

必须注意的四点：

1. **`dim` 与 Embedding 模型绑定**，写进配置 `EMBEDDING_DIM`（常见 1024 / 1536 / 3072，按你实际模型填）。集合建好后**不能改维度**，只能删集合重建。换 Embedding 模型等于全量重建索引，这个代价要提前知道。
2. `content` 必须显式给 `max_length`；写入前校验，超长时返回明确错误或自动再切分，不允许静默截断。
3. 索引用 `HNSW + COSINE`（归一化后用 `IP` 也可），`M=16`、`efConstruction=200` 起步；`category`、`document_id` 建标量索引，检索时用 `filter="category == '网络故障'"` 做预过滤。
4. `search` 的 `output_fields` 只取需要的字段，不要 `*`，否则网络传输会把 `content` 全拉回来。

```python
from pymilvus import MilvusClient, DataType

client = MilvusClient(uri=settings.milvus_uri)  # 路径由 .env 的 MILVUS_URI 提供

schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)
schema.add_field("id", DataType.VARCHAR, max_length=64, is_primary=True)
schema.add_field("document_id", DataType.INT64)
schema.add_field("content", DataType.VARCHAR, max_length=8192)
schema.add_field("category", DataType.VARCHAR, max_length=50)
schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=settings.embedding_dim)
schema.add_field("updated_at", DataType.INT64)

index_params = client.prepare_index_params()
index_params.add_index(
    field_name="embedding",
    index_type="HNSW",
    metric_type="COSINE",
    params={"M": 16, "efConstruction": 200},
)
client.create_collection("ticket_knowledge", schema=schema, index_params=index_params)
```

Milvus 只存检索必需字段；返回结果时按 `document_id` 批量回查 MySQL `knowledge_documents` 补标题和来源，页码从 `knowledge_chunks.metadata_json` 取。

### 7.3 本地怎么把 Milvus 跑起来（环境坑，先解决再写代码）

两条路，第一版建议用第一条：

| 方式 | 做法 | 适用 |
| --- | --- | --- |
| milvus-lite | `pip install milvus-lite`，`MilvusClient(uri=settings.milvus_uri)`，单文件、无容器 | 本地开发首选；Windows 先做最小启动验证 |
| Docker standalone | `docker compose` 起 etcd + minio + milvus 三个服务，`uri=http://localhost:19530` | 演示、部署、需要多客户端 |

注意事项：

- milvus-lite 只适合单机开发，不支持分布式与部分高级功能，**不要拿它当部署方案**。
- 本地 `.db` 文件与 docker 数据卷都要加进 `.gitignore`，不要提交仓库。
- 用 Docker 时服务端主版本要与 `pymilvus` 3.x 匹配，版本错配的典型报错是连接成功但建集合失败。
- `pymilvus 3.0.7` 文档字符串仍写 Milvus Lite 不支持 Windows，而 `milvus-lite 3.2.2` 声称 Windows 可用；Windows 开发先跑一个最小 `MilvusClient` 脚本验证，失败则改用 Docker standalone。

### 7.4 检索流程

```text
问题 → Query Embedding → Milvus Top-K（可加 category 过滤）→ 按 score 阈值过滤
  → 按 document_id 回查 MySQL → 返回原文 + 标题 + 来源 + 分数
```

阈值以下直接返回兜底话术：

> 当前知识库中没有找到足够相关的内容，建议补充故障现象或提交人工工单。

可选优化（第一版不做，面试可以讲思路）：向量召回 Top-20 → BM25 关键词召回 Top-20 → 去重合并 → rerank 模型精排取 Top-5。纯向量在命令、错误码这类字面精确匹配上容易失灵，混合检索能补上这个短板。

### 7.5 一致性要求（高频坑）

1. `knowledge_chunks.vector_id` 必须与 Milvus 主键一一对应并落库，且加唯一索引。
2. 删除文档：先删 Milvus 向量（按 `document_id` 过滤批量删），再删 chunks，再删 document；任一步失败要记录并允许 `reindex` 补偿。
3. 更新文档：删除旧向量 → 重新切分 → 重新向量化 → 写新向量，中间失败时 `vector_status` 置 `failed`，不要留下半套向量。
4. 提供 `reindex` 接口，处理向量写入失败后的补偿。
5. 删除时按 `document_id` 全量删，不要只按 `vector_id` 逐条删——逐条删在少量数据时看不出问题，数据量上来会漏。

---

## 八、环境配置

`.env.example`：

```env
APP_ENV=dev
APP_HOST=0.0.0.0
APP_PORT=8000
LOG_LEVEL=INFO
CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]

MYSQL_URL=mysql+aiomysql://user:password@localhost:3306/ticket_agent
REDIS_URL=redis://localhost:6379/0          # 可选；未设置时 logout 仅清前端 token，旧 token 到期前有效

JWT_SECRET=change-me
JWT_EXPIRE_MINUTES=720

# 对话模型与 Embedding 可以是不同厂商，Base URL 分开配置
CHAT_BASE_URL=https://api.example.com/v1
CHAT_API_KEY=your-chat-key
CHAT_MODEL=your-chat-model
CHAT_TIMEOUT_SECONDS=60
CHAT_TEMPERATURE=0.2

EMBEDDING_BASE_URL=https://api.example.com/v1
EMBEDDING_API_KEY=your-embedding-key
EMBEDDING_MODEL=your-embedding-model
EMBEDDING_DIM=1024

MILVUS_URI=../data/milvus/ticket.db         # 后端在 backend/ 下启动；docker 时改成 http://localhost:19530
MILVUS_COLLECTION=ticket_knowledge

UPLOAD_DIR=../data/uploads
MAX_UPLOAD_MB=20

RAG_TOP_K=5
RAG_SCORE_THRESHOLD=0.65
HISTORY_LIMIT=10
TOOL_TIMEOUT_SECONDS=10
MAX_TOOL_ROUNDS=3
```

规则：

1. 真实 `.env` 不提交仓库，只提交 `.env.example`；`.env` 放在 `backend/`。
2. 统一在 `backend/` 下启动后端（`uvicorn app.main:app --reload`），所以数据路径是 `../data/...`；首次启动前创建 `data/uploads`、`data/milvus`。
3. 所有配置通过 `pydantic-settings` 读取，业务代码不出现 `os.getenv`；缺少必填项时启动即报 `ValidationError`，不要等到运行时 `KeyError`。
4. `EMBEDDING_DIM` 必须与 7.2 的集合维度一致，改了模型就要同步改这里并重建集合。
5. `CORS_ORIGINS` 是 JSON 数组（pydantic-settings 对 `list[str]` 的默认解析方式）；缺了前端会直接报跨域。

---

## 九、开发流程（按阶段推进）

### 9.0 阶段总览

| 阶段 | 内容 | 完成标准 |
| --- | --- | --- |
| 0 | 准备知识库文档、种子数据、验收集、需求文档 | 数据齐备且格式统一 |
| 1 | 锁定依赖版本，建立项目骨架 | `requirements.txt` 可安装 |
| 2 | FastAPI 工程、配置、统一响应、全局异常 | `/health` 可访问，Swagger 可打开 |
| 3 | 数据模型与 Alembic 迁移 | 建表成功，迁移可重复执行 |
| 4 | 登录、JWT、RBAC 权限依赖 | 未登录/越权请求被正确拦截 |
| 5 | 工单 CRUD、分页、筛选 | 普通用户只能看自己的工单 |
| 6 | 知识库上传、切分、入库、删除 | 删除后 Milvus 同步清理 |
| 7 | Embedding + Milvus 检索 | 能召回相关片段并返回来源 |
| 8 | 工单分析 RAG 链 | 输出结构合法、来源可追溯 |
| 9 | LangGraph 状态、工具、图 | 工具调用命中预期，异常可恢复 |
| 10 | 对话接口与 SSE 流式输出 | 前端可实时渲染 token 与工具状态 |
| 11 | 异常、重试、降级 | AI 故障不影响工单主业务 |
| 12 | Vue 前端页面 | 完整业务闭环可操作 |
| 13 | 前后端联调 | 核心链路全部通过 |
| 14 | 跑验收集 | 明确通过率与失败原因清单 |
| 15 | README、接口文档、部署说明 | 他人按文档可独立启动 |

### 9.1 推荐的首批范围：阶段 0（精简版）+ 阶段 2 → 阶段 5

**先完成阶段 0 的精简版，然后严格按顺序做完阶段 2 到阶段 5，其余阶段先不动。**

这样安排的理由：

1. **形成第一个可运行闭环。** 阶段 2～5 合起来就是「能启动、能连库、能登录、能管工单」的后端骨架，不依赖大模型和 Milvus，任何机器都能跑通。
2. **后续模块都挂在这个骨架上。** RAG、Agent、SSE 都是往这个骨架里加模块，骨架稳了就不会推倒重来。
3. **问题可定位。** 如果一开始就接 LangGraph，模型报错时分不清是环境没配好、检索不准，还是图编排写错。
4. **阶段 0 要精简。** 首批只需要 3～5 篇知识库文档、2 条工单、2 个账号（user / admin）。14 篇文档、10～20 条历史工单、40 条验收集（10 条调参 + 30 条终验）留到第二批（阶段 6 之前）再补齐。
5. **阶段 1 不单独占时间。** 建 `requirements.txt`、装依赖，半小时内解决，直接并入阶段 2。

### 9.2 分批规划

| 批次 | 阶段 | 主要产出 | 参考耗时 | 进入下一批的前提 |
| --- | --- | --- | --- | --- |
| 第一批 | 0（精简）+ 2 → 5 | 可登录、可管工单的后端骨架 | 1～2 天 | 阶段 5 验收清单全部通过 |
| 第二批 | 6 → 7 → 8 | 知识库入库、语义检索、工单分析 | 2～3 天 | 固定问题能召回正确片段并看到分数 |
| 第三批 | 9 → 10 | LangGraph 工具调用、SSE 流式对话 | 2～3 天 | 工具命中预期，流式事件完整 |
| 第四批 | 11 → 13 | 异常降级、Vue 页面、前后端联调 | 2～3 天 | 浏览器里能走完完整业务流程 |
| 第五批 | 14 → 15 | 跑验收集、补文档 | 1 天 | 验收集通过率有量化结果 |

### 9.3 各阶段验收动作（做完必须逐条自测）

验收统一在 **Swagger（`/docs`）+ 数据库客户端 + 日志** 三处交叉确认，不靠"看着像跑通了"。

#### 阶段 0：数据准备（精简版）

- [ ] `data/knowledge/` 下至少有 3 篇文档，且结构包含「故障现象 / 排查步骤 / 处理方案」
- [ ] `knowledge_metadata.csv` 的 `file_path` 与真实文件路径完全一致，无错字、无中文空格
- [ ] 至少有 2 个账号（user / admin）和 2 条工单的种子数据
- [ ] `users.csv`、`tickets.csv` 可直接导入；`知识库说明.md` 不在入库清单中
- [ ] 抽查 1 篇文档：Markdown 标题层级正确，没有把表格塞成一行

**通过标准**：数据能被脚本直接读取，字段无空值、无编码乱码（UTF-8 无 BOM）。

#### 阶段 1：依赖与环境

- [ ] `pip install -r requirements.txt` 一次装完，无版本冲突报错
- [ ] `import langchain, langgraph, fastapi, pypdf` 均不报错；`create_async_engine("mysql+aiomysql://...")` 不报缺 `greenlet`
- [ ] `pip freeze` 生成锁定文件，`langchain` / `langchain-core` / `langgraph` 版本互相兼容

**通过标准**：干净虚拟环境能复现安装成功。
**失败信号**：装完后 import 报 `pydantic` 版本冲突，说明 LangChain 与 Pydantic 不匹配，优先降 LangChain，不要动 Pydantic。

#### 阶段 2：FastAPI 工程骨架

- [ ] `uvicorn app.main:app --reload` 启动无报错
- [ ] `/docs` 正常打开，所有已注册路由可见
- [ ] `/health` 返回 `{"code":0,"message":"success","data":{"status":"ok"}}`
- [ ] 故意传错参数（缺必填字段），返回统一结构而不是 FastAPI 默认的 `{"detail":[...]}`
- [ ] 故意访问不存在的路径，返回统一 404 结构
- [ ] `.env` 缺失时启动报出清晰的配置缺失提示，而不是在业务里抛 `KeyError`
- [ ] 日志中每次请求都有请求 ID、路径、耗时
- [ ] 前端 `localhost:5173` 直接跨域请求成功，不需要手写代理（CORS 已按 `CORS_ORIGINS` 生效）
- [ ] 统一响应体的 `code/message/data` 在 Swagger 示例中可直接看到，不是裸 dict

**通过标准**：错误格式与成功格式完全一致，前端统一读取响应体 `code` 判断成败。

#### 阶段 3：数据模型与迁移

- [ ] `alembic upgrade head` 建表成功，8 张核心表全部存在：users、tickets、knowledge_documents、knowledge_chunks、conversations、messages、analysis_tasks、ticket_status_logs
- [ ] `alembic downgrade base` 后再 `upgrade head` 仍成功（验证迁移可重复）
- [ ] 数据库客户端确认字段类型：`ai_analysis` 是 JSON、`content` 是 TEXT/MEDIUMTEXT、时间字段有默认值
- [ ] 唯一索引生效：插入重复 `username` 或 `ticket_no` 会报错
- [ ] 模型字段与本文档第四章逐字段核对，无遗漏

**通过标准**：删库重跑迁移一次成功，不需要手工补字段。

#### 阶段 4：登录与权限

- [ ] 注册后密码在库中是 bcrypt 哈希，不是明文
- [ ] 登录返回 `access_token`，带 token 调 `/api/auth/me` 能拿到当前用户
- [ ] 不带 token 访问受保护接口 → HTTP 401
- [ ] 带过期或伪造 token → 401，不是 500
- [ ] 普通用户访问管理员接口 → 403
- [ ] 被禁用账号（`status=0`）登录被拒绝

**通过标准**：无 token / 错 token / 过期 / 越权分别返回 HTTP 401/401/401/403，且 body.code 分别为 2001/2001/2002/2003。
**失败信号**：过期 token 返回 500，说明异常没被统一捕获。

#### 阶段 5：工单 CRUD

- [ ] 创建工单后 `ticket_no` 自动生成且不重复（并发创建 5 条不冲突）
- [ ] 分页正确：`page=1&page_size=10` 与 `page=2` 结果不重叠，`total` 准确
- [ ] 状态、故障类型、优先级、关键词四类筛选单独可用，组合使用结果正确
- [ ] 用户 A 只能看到自己的工单；按 ID 直接访问 B 的工单返回 403 或 404
- [ ] 管理员可看全部工单并修改状态
- [ ] 更新不存在的工单返回统一 404 结构
- [ ] `title` 为空、`priority` 非法值被参数校验拦截
- [ ] 状态只能按 pending → processing → resolved → closed 流转；resolved 缺少 solution 被拒绝，非法流转返回 4001，ticket_status_logs 有记录
- [ ] `PATCH .../delete` 后列表不可见，但数据库中仍有该工单且 `is_deleted=1`

**通过标准**：用两个账号在 Swagger 里交叉操作一遍，权限边界没有漏。

#### 阶段 6：知识库入库与删除

- [ ] 文本入库：`knowledge_documents` 与 `knowledge_chunks` 同步生成，`chunk_count` 与 chunks 行数一致
- [ ] 入库只处理 `knowledge_metadata.csv` 中的 14 个文件，`知识库说明.md` 不会被切分入库
- [ ] 文件入库：上传 `.md` 和 `.pdf` 各一份，均能解析出正文，无乱码
- [ ] 每个 chunk 都写了 `vector_id`，且与 Milvus 主键一一对应
- [ ] 集合的 `embedding` 维度与 `EMBEDDING_DIM` 一致，`describe_collection` 能看到 HNSW 索引已建
- [ ] `content` 超长时返回明确错误或自动再切分，不静默截断
- [ ] `vector_status` 从 `pending` 正确变为 `indexed`
- [ ] 删除文档后：MySQL 文档、chunks、Milvus 向量三处都查不到
- [ ] 故意让 Milvus 写入失败，`vector_status` 变为 `failed`，且能通过 `reindex` 补偿成功
- [ ] 重复上传同一文档不产生重复向量（或按预期生成新版本并清理旧版本）

**通过标准**：删除后直接用 Milvus 客户端检索，确实检不到。
**失败信号**：只删 MySQL 不删向量——本阶段最容易漏的一条。

#### 阶段 7：检索

- [ ] 用 10 条固定问题测试，至少 7 条能召回正确文档所在片段
- [ ] 返回结果包含 `content`、`title`、`source`、`score`
- [ ] 阈值以下的结果被过滤，无相关内容时返回空列表而不是乱召回
- [ ] 打印每条问题的实际 score，用于后续调阈值
- [ ] 跨类别干扰测试：问"打印机打不出来"不应召回 VPN 文档

**通过标准**：召回质量有数字（10 条命中几条），阈值有依据。粗测口径：10 条调参集 ≥7 条才进入下一阶段；最终验收按第十章用 30 条终验集 ≥24 条，两处不混用。

#### 阶段 8：工单分析

- [ ] `POST /analyze` 在 3 秒内返回 `task_id`，请求线程不等待模型
- [ ] `GET /analysis?task_id=...` 能依次观察到 `pending → running → done`，失败时为 `failed` 且带错误原因
- [ ] 同一工单已有 pending/running 任务时重复触发 `/analyze`，返回原 task_id，不重复创建任务
- [ ] 分析结果结构完整：`fault_type`、`possible_causes`、`steps`、`sources` 字段齐全且类型正确
- [ ] 结果写入 `tickets.ai_analysis`，刷新详情能看到
- [ ] 模型输出非法 JSON 时能回退为纯文本或返回明确错误，不 500
- [ ] 检索为空时输出"无法从知识库确认"类话术，不编造命令
- [ ] 同一工单分析两次结果稳定不漂移（温度不宜过高）

**通过标准**：结构化输出 10 次中至少 9 次可解析。

#### 阶段 9：LangGraph Agent

- [ ] 不需要工具的问题（如"你能做什么"）直接回答，不调用工具
- [ ] 需要知识的问题正确调用 `search_knowledge`，参数是用户问题而非空串
- [ ] 查询工单类问题正确调用 `query_ticket` 并拿到真实数据
- [ ] 用户 A 让 Agent 查询用户 B 的工单 ID 被拒绝（工具内部鉴权）
- [ ] 工具抛异常时，错误回传给模型，最终仍给出回答（不是直接 500）
- [ ] 工具最多调用 3 轮，超过后收敛
- [ ] 同一工具相同参数重复调用被拦截
- [ ] 多轮追问上下文正确带入（第二轮"那第二步呢"能接上）

**通过标准**：准备 8 条意图明确的问题，工具命中率 ≥ 7/8。

#### 阶段 10：对话与 SSE

- [ ] SSE 事件完整：工具轮次先 `tool_call` → `tool_result`（可多轮），检索完成后发 `sources`，回答 `token` 在工具结果之后，最后收到 `done`；无工具轮次可只有 `token` → `done`
- [ ] 前端断开连接后，后端日志显示资源释放，无堆积协程；已生成内容按 `partial` 落库或明确不保存
- [ ] 回答结束后 `messages` 表有完整记录，知识类问题 `sources_json` 不为空
- [ ] 刷新页面重新拉取历史消息，内容与流式时一致
- [ ] 模型中途报错时收到 `error` 事件后再收到 `done`，`done.status=failed/partial`，连接正常关闭

**通过标准**：用 `curl` 或 Swagger 直接观察事件流，不依赖前端。

#### 阶段 11：异常与降级

- [ ] 断开 Milvus：检索返回友好提示，工单 CRUD 不受影响
- [ ] 断开模型 API：聊天返回明确错误，工单功能正常
- [ ] 模型超时：有超时上限，不无限等待
- [ ] Redis 不可用：工单、登录、检索、普通聊天可用；登录限流不生效，logout 后旧 token 到期前仍有效（与 2.1 约定一致）

**通过标准**：逐个断服务测试，主业务无一处因 AI 故障不可用。

#### 阶段 12～13：前端与联调

- [ ] 未登录访问业务页面被路由守卫拦截
- [ ] 普通用户看不到管理员菜单
- [ ] 工单、知识库、聊天三个页面增删改查全部可用
- [ ] 聊天页能实时渲染 token、工具调用卡片、引用来源
- [ ] 接口报错时前端弹出统一错误提示，不是白屏
- [ ] 浏览器刷新后登录态与历史消息保持

**通过标准**：不用 Swagger，只在浏览器里完整走一遍业务。

#### 阶段 14～15：验收与文档

- [ ] 终验集 30 条全部跑完，输出「命中数 / 总数」与失败清单
- [ ] 终验集命中 ≥24/30；调参集 10 条不纳入终验分数
- [ ] 负样本编造率目标 0（无依据必须拒答）
- [ ] 按 README 从零启动一次，不靠记忆补步骤
- [ ] 数据库初始化、Milvus 启动、前后端启动三条命令齐全

**通过标准**：换一台机器照文档能跑起来。

### 9.4 关键约束

- 严格按阶段推进，**每阶段验收清单全绿再进入下一阶段**，不要一次性生成全部代码。
- 每阶段结束保留可运行状态，出问题能回退到上一个绿灯点。
- 前端页面在阶段 12 才动手；接口未定型之前写页面是最贵的返工。
- 阶段 6 的删除一致性必须当场做完，不要留到后面补。
- 阶段 7 必须先手工验证检索准，再让 LangGraph 去调用它。

---

## 十、验收标准

本章是**整体交付验收**（项目能不能交出去），与 9.3 的**阶段内自测**分工不同：9.3 是每做完一个阶段就自查的清单，本章是全部完成后一次性过的门禁。

### 功能

1. 注册、登录、token 过期后正确提示重新登录。
2. 工单创建、列表分页、筛选、详情、更新、状态流转、软删除全部可用。
3. 知识库支持文本与文件两种入库方式。
4. 删除知识库后，Milvus 中对应向量不再被检索到。
5. 工单分析返回结构化结果并写入 `ai_analysis`。
6. AI 助手支持多轮对话，刷新页面后历史消息仍在。
7. Agent 能正确检索知识库、查询工单、查询历史工单。
8. 流式输出包含 token、工具调用、来源、结束事件，事件顺序符合 5.5。

### 非功能

1. 除 SSE 外，所有接口统一 `{code, message, data}`。
2. 模型超时、Milvus 断开、工具异常均有明确错误提示且不导致服务崩溃。
3. 未登录访问受保护接口返回 401，越权返回 403。
4. 敏感配置不出现在代码与日志中。
5. 提供初始化脚本、测试账号、启动命令。

### RAG 质量

1. 终验集 30 条命中 ≥24 条（调参集 10 条不计入）。
2. 终验集 3 条负样本全部不编造（目标 100%）。
3. 有依据的回答均带来源标注，可回溯到具体片段；无依据时明确说明无法确认。

---

## 十一、风险与对策

| 风险 | 表现 | 对策 |
| --- | --- | --- |
| MySQL 与 Milvus 不一致 | 已删文档仍被检索 | vector_id 映射 + 删除顺序 + reindex 补偿 |
| 模型幻觉 | 知识库无内容仍给命令 | 相似度阈值 + 兜底话术 + 来源展示 |
| 工具调用失控 | 参数错误、死循环 | 参数校验 + 超时 + 最大轮次 + 去重 |
| 上下文膨胀 | token 超限、成本上升 | 历史限轮 + 工具结果截断 + 片段数量上限 |
| AI 服务不可用 | 工单功能被拖垮 | 每类外部调用设独立超时与熔断；AI 路由与工单路由分层，AI 故障只降级自身能力，不阻塞主业务 |
| JSON 输出非法 | 前端解析失败 | 结构化输出校验 + 失败回退纯文本 |

---

## 十二、面试讲解要点

这个项目在面试中真正值得讲的不是"我用了 LangChain"，而是：

1. 为什么把 Java 双后端改成 FastAPI 单体？——共享同一进程与依赖注入，省掉跨语言序列化和两套鉴权；但模型调用必须放在数据库事务之外，先落库再调模型，避免长事务占连接。
2. 工单分析和聊天为什么走两条链？——前者要可校验的结构化输出，后者要上下文连续。
3. 工单分析为什么做成异步任务而不是同步接口？——模型耗时常超网关超时，同步接口会拖死连接池。
4. RAG 的切分长度、重叠、Top-K、阈值怎么定的？依据是什么？
5. 知识库更新后如何保证 MySQL 与 Milvus 一致？删除为什么按 `document_id` 批量删而不是逐条删？
6. Agent 如何决定调用哪个工具？调用失败、超轮次如何恢复？
7. 多轮对话历史怎么存、怎么截断、怎么控制 token？
8. AI 服务故障时主业务如何不被拖垮？
9. 如何评估效果？——验收集、召回率、编造率、工具命中率，以及 `messages` 表里的延迟与 token 统计。

写简历时只写真正实现并验证过的模块，不把视频教程的全部功能当作自己独立完成的内容。

---

## 十三、给 AI 的生成指令（可直接使用）

> 请使用 FastAPI 搭建一个 IT 运维智能工单 Agent 后端，不要使用 Spring Boot。技术栈固定为：Python 3.12、FastAPI 0.169、Pydantic 2.14、SQLAlchemy 2.1 异步、MySQL 8、pymilvus 3.0（本地开发用 milvus-lite）、langchain 1.7、langchain-core 1.9、langchain-openai 1.8、langchain-text-splitters 1.2、langgraph 1.3。**不要使用 LangChain 0.x 的写法**（不要用 `langgraph.prebuilt.create_react_agent`、`AgentExecutor`），Agent 用 `StateGraph` 手写状态机，文本切分从 `langchain-text-splitters` 导入。
>
> 实现模块：JWT 登录鉴权与 RBAC、工单 CRUD 与分页筛选（不做物理删除，提供状态流转与软删除接口）、知识库文本/文件两类入库接口 + 切分 + Embedding + Milvus 入库 + 删除同步 + reindex、工单异步 RAG 分析（返回 task_id + 状态轮询）、多轮对话、工具调用、SSE 流式输出、历史消息持久化。
>
> 工程约束：所有 REST 接口统一返回 `ApiResponse{code,message,data}`，SSE 除外；错误码按 1xxx 参数 / 2xxx 鉴权 / 3xxx 资源 / 4xxx 业务 / 5xxx AI 分段；配置通过 pydantic-settings 读取，缺必填项启动即失败；CORS 按环境变量放行；模型、Milvus、工具调用失败必须有明确错误码与降级；知识库删除按 `document_id` 批量删向量；所有工具按当前登录用户鉴权，不能只信任模型传入的 ticket_id；模型调用一律放在数据库事务之外；SSE 由前端用 fetch+ReadableStream 携带 Bearer token 调用。
>
> 交付顺序：先输出项目结构、数据库表（含索引）、接口列表、错误码表、LangGraph 状态与工具定义、执行流程图，确认后再按阶段生成代码；每个阶段结束给出该阶段的验收自查结果。
