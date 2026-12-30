# API 文档

基础前缀 `/api`。除 `POST /api/chat/sessions/{id}/stream` 外，所有业务接口返回：

```json
{"code": 0, "message": "success", "data": {}}
```

鉴权：`Authorization: Bearer <JWT>`。分页参数 `page`（默认 1）与 `page_size`（默认 10，最大 100，超出按 100 处理）；分页响应的 `data` 为 `{list,total,page,page_size}`。

HTTP：2001/2002/2005 → 401；2003/2004 → 403；3001 → 404；9000 → 500；其余业务错误 HTTP 200 + `body.code`。

## 认证

| 方法 | 路径 | 权限 | 请求 |
| --- | --- | --- | --- |
| POST | `/api/auth/login` | 公开 | `{username,password}` → `{access_token,token_type,expires_in}` |
| GET | `/api/auth/me` | 登录 | 当前 `id,username,status,roles,permissions` |
| POST | `/api/auth/register` | `user:manage` | `{username,password(8～72 字节),role:"admin"|"user"}` |
| POST | `/api/auth/logout` | 登录 | 撤销当前 token 的 `jti` |

## 工单

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/tickets` | `ticket:read` | 分页筛选：`status,fault_type,priority,keyword,assignee_id,creator_id`；普通用户强制仅本人 |
| POST | `/api/tickets` | `ticket:create` | `{title,description,fault_type,priority}`；初始 `pending` |
| GET | `/api/tickets/{id}` | `ticket:read` | 含 `status_logs`；软删除工单 3001 |
| PUT | `/api/tickets/{id}` | `ticket:update` | 可改 `title,description,fault_type,priority,assignee_id`；不改状态/方案；`closed` 返回 4002 |
| PATCH | `/api/tickets/{id}/status` | `ticket:transition` | `{status,solution?}`；进入 `resolved` 必须有 `solution` |
| PATCH | `/api/tickets/{id}/close` | `ticket:transition` | 仅 `resolved → closed` |
| PATCH | `/api/tickets/{id}/delete` | `ticket:delete` | 软删除置 `is_deleted=1`，行仍在；无物理 DELETE 路由 |
| POST | `/api/tickets/{id}/analyze` | `ticket:analyze` + 资源归属 | 返回 `{task_id,status}`；已有 pending/running 任务返回原任务 |
| GET | `/api/tickets/{id}/analysis` | `ticket:read` + 资源归属 | `?task_id=` 查询，否则最新任务 |

状态机：`pending → processing → resolved → closed`，以及管理员可将 `resolved` 回退 `processing`。六类 `fault_type`：网络故障、远程接入、硬件外设、账号权限、应用软件、终端系统；优先级 `P1～P4`。

分析任务状态：`pending / running / done / failed`。完成时 `result` 结构：

```json
{
  "fault_type": "远程接入",
  "priority_suggestion": "P2",
  "possible_causes": ["VPN 配置损坏", "本地网络异常"],
  "analysis": "综合分析结论",
  "steps": ["检查本地网络", "重启 VPN 客户端"],
  "sources": [
    {"type": "knowledge", "document_id": 1, "chunk_id": "12", "title": "VPN 手册", "source": "内部手册", "score": 0.88},
    {"type": "history_ticket", "ticket_no": "TK...", "title": "VPN 历史工单", "score": 3}
  ],
  "degraded": false,
  "warnings": []
}
```

## 知识库

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/knowledge` | `knowledge:read` | 分页；`category,keyword` |
| POST | `/api/knowledge/text` | `knowledge:write` | `{title,category,content,source?,version?,author?}` |
| POST | `/api/knowledge/file` | `knowledge:write` | multipart：`title,category,file,source?,version?,author?`；支持 `.md/.txt/.pdf` |
| GET | `/api/knowledge/{id}` | `knowledge:read` | 元数据、`chunk_count`、`vector_status`、`vector_error` |
| DELETE | `/api/knowledge/{id}` | `knowledge:delete` | 同步按 `document_id` 批量删除 Milvus 向量 → 删除 MySQL chunks/文档 → 删除上传文件 |
| POST | `/api/knowledge/{id}/reindex` | `knowledge:reindex` | 同步重建：重新切分/Embedding/删旧向量/写新向量/替换 chunks |

`vector_status`：`pending,indexing,indexed,failed,reindexing,deleting`。只有 `indexed` 文档可被检索。重复内容（SHA-256 相同）返回 3002。Embedding 失败 5006、Milvus 失败 5005；入库失败时文档保留 `failed` 状态，可用 reindex 或删除（均支持重试）。

## 对话与 SSE

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/chat/sessions` | `chat:use` | `{ticket_id?,title?}`；关联工单必须可见 |
| GET | `/api/chat/sessions` | `chat:use` | 本人会话；`chat:read:any` 可看全部；分页 |
| GET | `/api/chat/sessions/{id}/messages` | `chat:use` + owner 或 `chat:read:any` | 分页，按消息 id 升序 |
| POST | `/api/chat/sessions/{id}/messages` | `chat:use` + 仅 owner | 非流式对话，返回 assistant 消息 |
| POST | `/api/chat/sessions/{id}/stream` | `chat:use` + 仅 owner | SSE；不会对 SSE 套 ApiResponse |
| DELETE | `/api/chat/sessions/{id}` | `chat:use` + 仅 owner | 物理删除会话并级联消息 |

消息角色 `user/assistant`，状态 `completed/failed/partial`；assistant 自带 `tool_calls_json,tool_results_json,sources_json,token_count,model_name,latency_ms`。历史上下文只加载最近 `HISTORY_LIMIT` 条 user 消息和 `completed` 的 assistant 消息。

### SSE 事件

```text
event: tool_call
data: {"id":"call_x","name":"search_knowledge","args":{"query":"VPN 超时"},"round":1}

event: tool_result
data: {"id":"call_x","name":"search_knowledge","ok":true,"count":3,"elapsed_ms":120,"error_code":null,"truncated":false,"preview":"..."}

event: sources
data: {"sources":[{"type":"knowledge","document_id":1,"chunk_id":"12","title":"VPN 手册","source":"内部手册","score":0.88}]}

event: token
data: {"content":"根据知识库"}

event: done
data: {"message_id":101,"status":"completed","finish_reason":"stop","warnings":[]}
```

- 正常顺序：工具事件（最多 3 轮）→ `sources` → `token*` → `done`；无工具也先发 `sources`（可为空）。
- 非致命工具错误：`tool_result.ok=false` + `error_code`，最终回答仍可成功，`done.status=completed`、`warnings` 带错误码。
- 致命错误：`error` 后必发 `done`；已有部分内容为 `partial`，否则 `failed`。
- 建立 SSE 前失败的鉴权/参数/归属校验返回普通 JSON，不建立流。
- 请求头由 `fetch` 携带 Bearer，**不要通过查询参数传 token**。客户端断开时服务端将已生成内容保存为 `partial`。
- `/api/chat/sessions/{id}/messages` 返回 `code=0` 表示整轮模型执行成功；模型/工具失败时对应错误码和已保存的 assistant 消息可在历史记录中查看。

## 错误码

| code | 含义 | HTTP |
| --- | --- | --- |
| 0 | 成功 | 200 |
| 1001 | 参数校验失败 | 200 |
| 1002 | 不支持的文件类型 | 200 |
| 1003 | 文件超限 | 200 |
| 1004 | 文件内容无法解析 | 200 |
| 2001 | 凭据无效/未认证 | 401 |
| 2002 | token 过期 | 401 |
| 2003 | 无权限/越权资源 | 403 |
| 2004 | 账号已禁用 | 403 |
| 2005 | token 已撤销 | 401 |
| 3001 | 资源不存在 | 404 |
| 3002 | 资源冲突（用户名/知识内容重复） | 200 |
| 4001 | 工单状态流转非法 | 200 |
| 4002 | closed 工单不可变 | 200 |
| 4003 | 解决工单缺少 solution | 200 |
| 4004 | 工单已软删除 | 200 |
| 4005 | 知识库文档正在处理中 | 200 |
| 5001 | 模型超时 | 200 |
| 5002 | 模型输出不符合预期格式 | 200 |
| 5003 | 检索失败 | 200 |
| 5004 | 工具执行失败/参数非法/超时/重复调用 | 200 |
| 5005 | 向量库不可用 | 200 |
| 5006 | Embedding 失败 | 200 |
| 5007 | 模型调用失败 | 200 |
| 5008 | 模型上下文超限 | 200 |
| 9000 | 未分类内部错误 | 500 |

