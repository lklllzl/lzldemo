# Aurora Ops · 前端

IT 运维智能工单 Agent 的前端工作台，基于 **Vue 3 + Vite + TypeScript + Pinia + Vue Router + Element Plus + Axios** 实现。视觉上采用自研的 Aurora 极光设计系统：深色侧边栏、蓝紫极光渐变、玻璃质感卡片与轻量动效，桌面端与移动端均可用。

> 后端位于 [`../backend`](../backend)，接口文档见 [`../docs/api.md`](../docs/api.md)。

## 界面预览

| 登录 | 工作台 |
| --- | --- |
| ![登录页](docs/screenshots/login.png) | ![工作台](docs/screenshots/dashboard.png) |

| 工单中心 | 工单详情与 AI 分析 |
| --- | --- |
| ![工单中心](docs/screenshots/tickets.png) | ![工单详情](docs/screenshots/ticket-analysis.png) |

| 运维知识库 | AI 助手 |
| --- | --- |
| ![知识库](docs/screenshots/knowledge.png) | ![AI 助手](docs/screenshots/assistant.png) |

<p align="center">
  <img src="docs/screenshots/mobile-assistant.png" width="320" alt="移动端 AI 助手" />
</p>

> 预览图使用受控示例数据生成，用于展示有数据时的界面形态；实际运行时会实时请求后端接口。

## 已实现功能

- **登录与鉴权**：用户名密码登录、JWT 本地持久化、自动恢复登录态、401 统一清理并跳转登录页、登录后回跳原目标页面；登录页会记住路由守卫拦截前的地址。
- **权限驱动的界面**：菜单、按钮与路由都按 `permissions` 控制。普通用户看不到「用户管理」菜单，也没有知识库写入、索引重建、删除、工单流转等入口；直接访问 `/users` 会进入 403 页面。
- **工作台**：欢迎区、工单指标卡、7 天新增趋势、状态分布环图、最近工单、知识库健康概览与最近会话入口，数据全部来自真实接口。
- **工单中心**：分页、关键词与故障类型/优先级/状态筛选、状态计数页签、新建工单、编辑工单、分配处理人、开始处理、填写处理方案并标记已解决、重新打开、关闭工单、软删除、状态流转时间线。
- **工单 AI 分析**：提交异步分析任务、轮询任务状态、展示可能的故障类型/优先级建议、综合分析、可能原因、排查步骤、知识库与历史工单引用来源、降级提示；失败时展示错误原因并保留旧结果。
- **运维知识库**：在线文本与 `.md/.txt/.pdf` 文件入库、故障手册模板、拖拽/选择文件、分类与关键词筛选、网格卡片、索引进度/失败状态、重建索引、删除文档（同步清理向量与文件）、文档详情抽屉。
- **AI 助手**：会话列表与搜索、历史消息、刷新后恢复上次会话、SSE 实时输出、Markdown 渲染、工具调用卡片（可展开参数与结果预览）、引用来源、告警/错误提示、复制回答、停止生成、开启新对话、删除自己的会话。
- **工单上下文对话**：从工单详情点击「咨询 AI 助手」会自动带上工单上下文，创建会话时调用后端 `ticket_id` 关联能力。
- **用户管理**：管理员创建账号并分配管理员/普通用户角色，展示角色能力边界、账号创建成功反馈与表单校验。
- **体验细节**：全局命令面板（`Ctrl/⌘ + K`）、折叠侧边栏、移动端抽屉导航、骨架屏、统一空状态、过渡动效、`prefers-reduced-motion` 支持。

## 快速开始

### 1. 启动后端

按 [`../backend/README.md`](../backend/README.md) 的说明启动 FastAPI，默认地址为 `http://127.0.0.1:8000`。健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

本地开发管理员账号：`admin / Admin@123456`（仅用于本地开发环境）。

### 2. 启动前端

环境要求：Node.js **20.19+ / 22.12+**（本机使用 Node 24.18.1 完成验收），npm 可用。

```powershell
cd frontend
npm install
npm run dev
```

打开 <http://127.0.0.1:5173>。Vite 会把 `/api` 与 `/health` 代理到 `http://127.0.0.1:8000`，本地开发不需要额外配置 CORS。

如果后端不在默认地址，可在启动前设置环境变量：

```powershell
$env:VITE_DEV_PROXY_TARGET = "http://127.0.0.1:8001"
npm run dev
```

### 3. 构建与预览

```powershell
npm run build      # 类型检查 + 生产构建，产物位于 dist/
npm run preview    # 本地预览生产构建，默认 http://127.0.0.1:4173
```

部署到静态服务器时，需要把 `VITE_API_BASE_URL` 设置为后端完整地址（例如 `https://ops-api.example.com`），并在后端 `CORS_ORIGINS` 中加入前端域名。使用 history 路由，Web 服务器需要将未知路径回退到 `index.html`。

## 常用脚本

| 命令 | 说明 |
| --- | --- |
| `npm run dev` | 启动 Vite 开发服务器（127.0.0.1:5173） |
| `npm run build` | `vue-tsc -b` 类型检查后执行 Vite 生产构建 |
| `npm run typecheck` | 仅运行 Vue / TypeScript 类型检查 |
| `npm run preview` | 预览 `dist` 生产产物（127.0.0.1:4173） |

## 环境变量

复制 `.env.example` 为 `.env.local` 后按需修改：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `VITE_API_BASE_URL` | 空 | 为空时请求同源 `/api`，由 Vite 开发/预览代理转发；前后端分开部署时填写后端完整地址 |
| `VITE_DEV_PROXY_TARGET` | `http://127.0.0.1:8000` | Vite 开发与预览代理的后端目标地址（在 `vite.config.ts` 中读取，不属于客户端变量） |

## 设计系统

- **色彩**：以 Indigo `#5856e8` 与 Teal `#0fb493` 为主色，深海军蓝侧边栏，浅灰紫页面底色与低饱和极光光晕。
- **排版**：Manrope Variable 用于数字与英文，中文使用系统字体栈；关键数字使用等宽数字特性。
- **组件**：业务表单与弹层为自研组件，Element Plus 负责消息提示、确认框与中文 locale；全局样式统一了圆角、阴影、间距与交互反馈。
- **动效**：卡片入场、列表悬浮、弹窗缩放、抽屉滑入与消息流打字指示均使用统一缓动曲线；遵守系统的「减少动态效果」偏好。
- **响应式**：≤1024px 侧边栏变为抽屉；≤980px AI 会话列表变为侧滑面板；工作台、工单、知识库在手机宽度下均有独立排版。

## 目录结构

```text
frontend/
├── docs/screenshots/          # 界面预览图
├── public/favicon.svg
├── src/
│   ├── api/                   # Axios 实例与 auth/tickets/knowledge/chat 接口封装
│   ├── components/            # 弹窗、抽屉、分页、图表、工单与知识库业务组件
│   ├── layouts/AppLayout.vue  # 侧边栏、顶栏、命令面板与路由出口
│   ├── router/index.ts        # 路由、元信息与登录/权限守卫
│   ├── stores/auth.ts         # Pinia 登录态与权限
│   ├── styles/index.css       # 全局设计令牌与公共样式
│   ├── types/index.ts         # 与后端接口对应的 TypeScript 类型
│   ├── utils/                 # 时间、标签、Markdown、存储、弹层栈等工具
│   └── views/                 # 登录、工作台、工单、知识库、AI 助手、用户管理等页面
├── index.html
├── vite.config.ts
└── package.json
```

## 接口约定与关键实现

### 统一响应与错误处理

- `src/api/http.ts` 的响应拦截器统一读取 `{ code, message, data }`：只有 `code === 0` 才返回 `data`，否则抛出带错误码的 `ApiError`。
- HTTP 401 或错误码 `2002/2005` 会清理本地 token 并跳转登录页；403、404、5xxx 与业务错误均通过 `ElMessage` 或页面内提示统一呈现。
- 分页接口统一使用 `{ list, total, page, page_size }`；日期按后端存储的无时区 UTC 时间解析后再按浏览器本地时区展示。

### SSE 流式对话

- 对话流使用 `fetch + ReadableStream + AbortController`，通过 `Authorization: Bearer <token>` 传 JWT，**不把 token 放进 URL**。
- 解析 `tool_call → tool_result → sources → token* → done`，同时兼容 `: ping` 心跳与未知事件；`error` 后仍会等待 `done` 收尾。
- 流式期间实时渲染 token、工具卡片与来源，支持「停止生成」；完成后同步会话列表，刷新页面会从服务端历史恢复消息与引用。
- 支持管理员只读查看其他成员的会话：隐藏删除按钮、禁用输入框并展示只读提示（与后端“仅会话所有者可发送/删除”的约束保持一致）。

### 后端能力边界对应的前端处理

| 当前后端边界 | 前端对应处理 |
| --- | --- |
| 没有用户列表接口 | 用户管理页聚焦于创建账号与角色说明；工单编辑时通过「分配给我 / 暂不分配 / 指定用户 ID」设置处理人 |
| 没有角色修改、重置密码接口 | 页面不提供这些操作，并在页面说明中明确提示 |
| 知识库没有正文读取接口 | 文档详情展示元数据、向量状态、分块数量与内容指纹，不伪造正文预览 |
| 业务错误常以 HTTP 200 + `code` 返回 | Axios 拦截器按 `code` 判断，而不是仅看 HTTP 状态 |

## 验收记录

- `npm run typecheck` 通过，`npm run build` 通过（Vite 8.4.6）。
- 真实后端联调通过：未登录重定向与登录回跳、错误密码提示、工单创建（含空表单校验）、编辑并分配处理人、开始处理、填写处理方案并标记已解决、重新打开、关闭、软删除；知识库文本/文件弹窗校验与模板插入；用户管理校验；AI 助手空状态与移动端菜单。
- 受控示例数据下完成视觉验收：带数据的工作台趋势与分布图、工单列表与详情 AI 分析、知识卡片与详情抽屉、带工具卡片/参考来源/引用角标的 SSE 对话、命令面板与权限越权页。
- 桌面端（1440×1000）与移动端（390×844）主要页面均无横向溢出。
- 本轮验收未使用真实大模型 Key（后端 `.env` 为占位配置）；SSE 成功路径使用与接口契约一致的受控流式响应验证，真实失败链路仍由页面统一错误状态承接。

## 后续可扩展项

- 接入真实模型后补充端到端 AI 质量验收；
- 后端提供用户列表/角色管理/重置密码接口后，补齐成员表格与筛选；
- 知识库正文读取接口就绪后，在详情抽屉内增加正文预览与分块查看；
- 如需长期维护，可把本项目的受控示例数据验收脚本整理为独立的 Visual Regression 测试。
