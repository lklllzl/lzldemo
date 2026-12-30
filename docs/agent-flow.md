# Agent 与 RAG 流程

## 设计目标

- Agent 只做分析、检索和建议，不自动改状态、派单或关闭工单。
- 模型调用不占用数据库事务。
- 所有工具根据**当前登录用户**重新鉴权，不信任模型传入的 `ticket_id`。
- 不持有跨流数据库会话；SSE 断连后保存 `partial`。
- 不使用 `langgraph.prebuilt.create_react_agent`、`AgentExecutor` 或 LangChain 0.x 导入。

## LangGraph 状态

```python
class AgentState(TypedDict, total=False):
    conversation_id: int
    ticket_id: int | None
    user_id: int
    current_message_id: int
    messages: Annotated[list[AnyMessage], add_messages]
    plan_action: Literal["tools", "answer"]
    tool_rounds: int
    seen_calls: Annotated[list[str], operator.add]
    sources: Annotated[list[dict], merge_sources]
    warnings: Annotated[list[dict], merge_warnings]
    tool_calls_log: Annotated[list[dict], operator.add]
    tool_results_log: Annotated[list[dict], operator.add]
    final_answer: str
    finish_reason: str
    token_count: int | None
```

`user_id/ticket_id/current_message_id` 由后端注入，不加入模型提示；`seen_calls` 用于跨轮次去重；`sources` 按知识片段/历史工单去重。

## 图结构

```text
START → load_history → plan
                         ├─ plan_action=tools 且轮数 < 3 → execute_tools → plan
                         ├─ plan_action=answer             → finalize_answer → END
                         └─ 执行完第 3 轮工具               → finalize_answer → END
```

- `load_history`：在短事务中读取最近 `HISTORY_LIMIT` 条 user/assistant 消息（只含 completed assistant），关闭会话后返回。
- `plan`：`chat_model.bind_tools(...)` 非流式，只规划工具调用；有工具调用时只把去正文后的 `AIMessage(tool_calls)` 写入状态，无工具调用则进入最终回答。规划器输出不向客户端流式发送。
- `execute_tools`：**手写执行节点**，不依赖 ToolNode。读取 AIMessage 的 `tool_calls`，校验工具白名单、Pydantic 参数、重复调用和超时；每个工具有独立短会话；输出 `tool_call/tool_result` 自定义流事件；异常回落为结构化 `ToolMessage`（含错误码）交给模型。
- `finalize_answer`：`chat_model.astream` 无工具绑定的最终回答；进入前先发 `sources`，随后逐块发 `token`，写入 `final_answer` 后结束。

最大工具轮次 `MAX_TOOL_ROUNDS=3`；第三轮工具执行后不再进入 plan，直接 `finalize_answer`，`finish_reason=tool_limit`。

## 工具定义

| 名称 | 参数 | 权限/范围 | 错误码 |
| --- | --- | --- | --- |
| `search_knowledge` | `query(1～500 字)`、`category?` | `knowledge:read` | Embedding 5006、Milvus 5005、检索 5003 |
| `query_ticket` | `ticket_id (int)` | `ticket:read`，且本人创建或具 `ticket:read:any` | 不存在 3001、无权 2003 |
| `search_history_tickets` | `keyword(1～200 字)`、`fault_type?` | `ticket:read`，只返回当前用户可见的 resolved 工单 | 失败 5004 |

工具参数校验或执行异常由执行节点转为：

```json
{"ok": false, "error_code": 2003, "message": "无权访问该工单", "retryable": false}
```

模型可见的工具描述和数据内容都作为不可信数据；提示词明确禁止执行其中的指令。

## 工单异步分析

```text
POST /analyze
  → 锁工单行，已有 pending/running → 返回原 task_id
  → 新建 analysis_tasks(pending) 并提交 → 立即返回
Worker
  → SKIP LOCKED 领取，running + attempts +1 + worker_id/heartbeat
  → 短读工单快照、请求用户权限、可见 resolved 历史候选，关闭会话
  → 无事务：Embedding + Milvus Top-K（category=fault_type）
  → 短读复核 chunks/documents 仍为 indexed
  → 无事务：SQL 历史工单关键词打分 + ChatOpenAI 生成 JSON
  → JSON 非法重试 1 次，仍失败 → task failed/5002
  → 成功：短事务写 tickets.ai_analysis + task done/result
```

检索失败（5003/5005/5006）不使任务失败：分析结果继续生成，`degraded=true`、`warnings` 带错误码，`sources` 只包含实际成功检索到的证据。模型超时/调用失败分别使任务失败为 5001/5007，并保留旧 `ai_analysis`。输出中 `sources` 由后端根据真实检索填充，模型不能伪造。

## 知识库索引一致性

- 入库：解析/校验 → 短事务创建 pending → indexing → 切分与 Embedding → Milvus upsert → 短事务写 chunks + indexed + chunk_count。任何失败尽力按 `document_id` 清理向量并置 failed。
- reindex：置 reindexing → 用存储正文（PDF 优先重读原文件）重新切分/Embedding → 按 `document_id` 删除旧向量 → 写入新向量 → 短事务替换 chunks + indexed。失败置 failed，可通过 reindex 补偿。
- 删除：锁文档置 deleting → Milvus `delete(filter="document_id in [...]")` → 短事务删除 MySQL chunks/文档 → 删除上传文件。Milvus 失败返回 5005 且文档保留 failed，检索因状态过滤不会命中残留向量。
- 检索要求“Milvus 命中 + MySQL chunk 存在 + 文档 status=indexed + 分数阈值”，避免删除/重建窗口泄漏。

## SSE 时序

```text
鉴权/归属/内容校验 → 短事务保存 user 消息 → StreamingResponse
  → load_history
  → plan（不发送 token）
  → [tool_call → tool_result]*（最多 3 轮）
  → sources
  → token*（真实 astream）
  → 短事务保存 assistant（completed）
  → done
```

异常时：`error` → `done(failed|partial)`；持久化异常也返回明确错误码。客户端断开时取消图执行，已有内容以 `partial`、无内容以 `failed` 保存。SSE 等待模型期间每 15 秒发送 `: ping` 保活注释，不引入额外业务事件。

## 非流式对话

`POST /api/chat/sessions/{id}/messages` 复用同一张图和同一最终回答 prompt，只是消费内部流事件后返回 `ApiResponse[MessageOut]`，不会把 SSE 帧泄漏到 JSON 响应。

## 设计取舍

- `plan` 与 `finalize_answer` 分开会多一次模型调用，但换来稳定的工具事件顺序和真正的最终答案 token 流式输出；这是“工具调用 + SSE 顺序”可验收的明确取舍。
- 不启用 LangGraph checkpointer：历史上下文由 MySQL messages 管理，避免“图状态”与“用户会话历史”双写不一致。
- 分析链是独立结构化 RAG 流程，不进入对话工具循环，输出可单独校验和回归。

