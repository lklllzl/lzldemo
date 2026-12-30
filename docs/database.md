# 数据库设计

MySQL 8、InnoDB、`utf8mb4_0900_ai_ci`；时间存 UTC 的 `DATETIME(6)`。迁移由 Alembic 管理，共 13 张业务表。

## RBAC 与认证

- `users(id, username, password_hash, status, created_at, updated_at)`：`UNIQUE uk_users_username(username)`。
- `roles(id, code, name, description, is_system, created_at, updated_at)`：`UNIQUE uk_roles_code(code)`。
- `permissions(id, code, name, description, created_at)`：`UNIQUE uk_permissions_code(code)`。
- `user_roles(user_id, role_id, created_at)`：主键 `(user_id, role_id)`；`idx_user_roles_role_id`；FK CASCADE。
- `role_permissions(role_id, permission_id, created_at)`：主键 `(role_id, permission_id)`；`idx_role_permissions_permission_id`；FK CASCADE。
- `revoked_tokens(jti PK, user_id, expires_at, revoked_at)`：`idx_revoked_tokens_user`、`idx_revoked_tokens_expires`；FK users CASCADE。

内置 `admin`（14 个权限）与 `user`（`ticket:create`、`ticket:read`、`ticket:analyze`、`knowledge:read`、`chat:use`）。普通用户仅能访问本人创建的工单；管理员具有 `ticket:read:any`、`chat:read:any` 等。

## 工单

- `tickets(id, ticket_no, title, description, fault_type, priority, status, creator_id, assignee_id, ai_analysis JSON, solution, is_deleted, resolved_at, created_at, updated_at)`
  - `UNIQUE uk_tickets_ticket_no(ticket_no)`
  - `idx_tickets_creator_status(creator_id,status,is_deleted,created_at)`
  - `idx_tickets_status_updated(status,is_deleted,updated_at)`
  - `idx_tickets_assignee_status(assignee_id,status,is_deleted,created_at)`
  - `idx_tickets_fault_priority(fault_type,priority,is_deleted,created_at)`
  - CHECK：`status IN ('pending','processing','resolved','closed')`、`priority IN ('P1','P2','P3','P4')`
- `ticket_status_logs(id, ticket_id, from_status, to_status, operator_id, created_at)`
  - `idx_ticket_status_logs_ticket_created(ticket_id,created_at)`、`idx_ticket_status_logs_operator(operator_id)`；FK tickets `ON DELETE RESTRICT`。

状态机：`pending → processing → resolved → closed`；`resolved → processing` 允许管理员回退；`resolved` 必须写 `solution`，`resolved_at` 保存首次解决时间。无物理删除，`is_deleted` 仅由 `PATCH /api/tickets/{id}/delete` 置位。`creator_id/assignee_id` 不做硬外键，以保留审计历史。

## 知识库

- `knowledge_documents(id, title, category, source_type, source_path, source, version, author, content MEDIUMTEXT, content_hash, chunk_count, vector_status, vector_error, created_at, updated_at)`
  - `UNIQUE uk_knowledge_documents_content_hash(content_hash)` 防重复入库
  - `idx_knowledge_documents_category`、`idx_knowledge_documents_status_updated`、`idx_knowledge_documents_updated`
- `knowledge_chunks(id, document_id, chunk_index, content, vector_id, metadata_json, created_at)`
  - `UNIQUE uk_knowledge_chunks_vector_id(vector_id)`
  - `UNIQUE uk_knowledge_chunks_document_chunk(document_id,chunk_index)`
  - `idx_knowledge_chunks_document_id`；FK knowledge_documents `ON DELETE CASCADE`

`vector_id` 与 Milvus 主键一一对应。`vector_status` 为 `pending/indexing/indexed/failed/reindexing/deleting`。检索先查 Milvus，再以 `vector_id` 回查 MySQL 且要求文档 `vector_status='indexed'`，所以删除/重建期间的残留向量不会被返回。

Milvus 集合字段：`id VARCHAR(64) PK`（vector_id）、`document_id INT64`、`category VARCHAR(50)`、`embedding FLOAT_VECTOR(dim=EMBEDDING_DIM)`。默认 HNSW + COSINE（`M=16, efConstruction=200`），`MILVUS_INDEX_TYPE=FLAT` 可回退；`document_id` 与 `category` 建 INVERTED 标量索引。删除和重建清理使用 `filter="document_id in [..]"`，不是逐条按主键删除。

## 对话

- `conversations(id, user_id, title, ticket_id, created_at, updated_at)`：`idx_conversations_user_updated`、`idx_conversations_ticket_id`
- `messages(id, conversation_id, role, content MEDIUMTEXT, status, error_code, error_message, tool_calls_json, tool_results_json, sources_json, token_count, model_name, latency_ms, created_at)`：`idx_messages_conversation_id_id`；FK conversations CASCADE。

每轮保存 user 与 assistant 消息。assistant 消息状态 `completed/failed/partial`；工具调用/结果摘要与来源保存在 assistant 的 JSON 字段。加载模型上下文只取 user 和 completed assistant，最多 `HISTORY_LIMIT` 条。

## 异步任务

- `analysis_tasks(id, task_id, ticket_id, requested_by, status, result JSON, error_code, error, attempts, worker_id, heartbeat_at, started_at, finished_at, created_at, updated_at)`
  - `UNIQUE uk_analysis_tasks_task_id(task_id)`
  - `idx_analysis_tasks_ticket_created`、`idx_analysis_tasks_ticket_status`、`idx_analysis_tasks_status_heartbeat`

状态：`pending/running/done/failed`。worker 在短事务内使用 `FOR UPDATE SKIP LOCKED` 领取任务，并在模型调用期间只通过独立短事务更新心跳；超时未心跳的 running 任务会被重新入队，超过 `ANALYSIS_MAX_ATTEMPTS` 则失败。最终写入用 `task_id + worker_id + attempts` 做 fencing，防止失联 worker 覆盖新 worker 的结果。

## 迁移

```powershell
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
```

初始迁移同时写入内置角色、权限和角色权限关系。首个管理员通过 `python -m app.cli create-admin` 创建。

