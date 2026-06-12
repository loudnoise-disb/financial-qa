# 金融长文档智能问答平台 — API 设计文档

## 概述

本文档定义了金融长文档智能问答平台前后端之间的全部 HTTP API 接口规范。后端采用 Flask 框架，网关层使用 Nginx，会话数据以 JSONL 文件存储。API 设计风格为 RESTful，流式响应采用 Server-Sent Events (SSE)。

**Base URL**: `/api`

---

## 一、数据模型

### 1.1 Session（会话）

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | String | 是 | 会话唯一标识，由后端生成 |
| `title` | String | 是 | 会话标题，取自用户首条消息前 20 字 |
| `createdAt` | String (ISO 8601) | 是 | 创建时间 |
| `deepThinking` | Boolean | 否 | 该会话首条消息是否启用了深度思考 |
| `messages` | Array\<Message\> | 否 | 消息列表（仅详情接口返回） |

### 1.2 Message（消息）

| 字段 | 类型 | 角色 | 说明 |
|------|------|------|------|
| `id` | String | 通用 | 消息唯一标识 |
| `role` | Enum: `user` / `assistant` | 通用 | 消息角色 |
| `content` | String | 通用 | 消息正文。用户消息为纯文本，AI 消息为 Markdown |
| `timestamp` | String (ISO 8601) | 通用 | 消息时间戳 |
| `deepThinking` | Boolean | user | 该条消息是否启用深度思考 |
| `files` | Array\<FileMeta\> | user | 附带的文件列表 |
| `thinkingProcess` | String \| null | assistant | 深度思考过程文本（仅深度思考开启时） |
| `sources` | Array\<Source\> | assistant | 引用来源列表 |

### 1.3 FileMeta（文件元信息）

| 字段 | 类型 | 说明 |
|------|------|------|
| `fileId` | String | 服务端文件标识 |
| `name` | String | 文件名 |
| `size` | Number | 文件大小（字节） |
| `mimeType` | String | MIME 类型 |

### 1.4 Source（引用来源）

| 字段 | 类型 | 说明 |
|------|------|------|
| `doc` | String | 引用的文档名称 |
| `page` | Number \| null | 引用的页码（可选） |
| `fileId` | String \| null | 关联的已上传文件 ID，用于点击跳转到原文预览 |

---

## 二、接口详情

### 2.1 获取会话列表

获取当前用户的所有会话，用于侧边栏渲染。不返回消息体。

```
GET /api/sessions
```

**Query Parameters**（可选）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `sort` | String | `createdAt` | 排序字段 |
| `order` | String | `desc` | 排序方向 `asc` / `desc` |

**响应 `200 OK`**

```json
{
  "sessions": [
    {
      "id": "sess_abc123",
      "title": "查询2024年第三季度财务数据",
      "createdAt": "2026-06-11T09:30:00Z"
    },
    {
      "id": "sess_def456",
      "title": "合同违约责任条款分析",
      "createdAt": "2026-06-10T14:20:00Z"
    }
  ]
}
```

**后端实现要点**

- 扫描 JSONL 会话文件目录，读取每个文件的元信息行（首行）
- 按 `createdAt` 降序排列返回

---

### 2.2 创建会话并发送首条消息（合并接口）

用户在首页发送首条消息时，一步完成"创建会话 + 发送消息 + 获取流式回答"，避免两次网络往返。

```
POST /api/sessions
Content-Type: application/json
Accept: text/event-stream
```

**请求体**

```json
{
  "content": "请帮我查询2024年第三季度的财务数据",
  "deepThinking": true,
  "fileIds": ["file_001"]
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `content` | String | 是 | 用户首条消息文本 |
| `deepThinking` | Boolean | 否 | 是否启用深度思考模式，默认 `false` |
| `fileIds` | Array\<String\> | 否 | 已上传文件的 ID 列表 |

**响应 `Content-Type: text/event-stream`**

首先发送会话信息事件，然后接续 SSE 消息流：

```
event: session_created
data: {"id": "sess_abc123", "title": "查询2024年第三季度财务数据", "createdAt": "2026-06-11T10:00:00Z"}

event: start
data: {"messageId": "msg_002"}

event: content
data: {"chunk": "## 分析结果\n\n"}

...（后续 SSE 事件与 2.5 节相同）

event: done
data: {"messageId": "msg_002", "timestamp": "2026-06-11T10:00:15Z"}
```

**后端实现要点**

- 生成唯一 session ID，创建 JSONL 文件
- 会话标题从 `content` 截取前 20 字自动生成
- 写入会话元信息和用户消息后，立即启动智能体流程
- 通过 SSE 先推送 `session_created` 事件，再推送 AI 回复流

> **注意**：前端收到 `session_created` 事件后，应立即更新 URL 为 `/chat/{sessionId}`（使用 History API 的 `replaceState`），避免用户刷新页面时重复创建会话。

---

### 2.3 获取会话详情

获取单个会话的完整信息，包含所有历史消息。

```
GET /api/sessions/{sessionId}
```

**路径参数**

| 参数 | 类型 | 说明 |
|------|------|------|
| `sessionId` | String | 会话 ID |

**响应 `200 OK`**

```json
{
  "id": "sess_abc123",
  "title": "查询2024年第三季度财务数据",
  "createdAt": "2026-06-11T10:00:00Z",
  "deepThinking": false,
  "messages": [
    {
      "id": "msg_001",
      "role": "user",
      "content": "请帮我查询2024年第三季度的财务数据，包括营业收入和净利润。",
      "deepThinking": false,
      "files": [],
      "timestamp": "2026-06-11T10:00:00Z"
    },
    {
      "id": "msg_002",
      "role": "assistant",
      "content": "## 营业收入\n\n| 指标 | 金额（亿元） | 同比增长 |\n|------|-------------|----------|\n| 营业收入 | 1,285.6 | +12.3% |\n\n> 数据来源：2024年第三季度报告 第12页",
      "thinkingProcess": null,
      "sources": [
        { "doc": "2024年第三季度报告", "page": 12 },
        { "doc": "2024年第三季度报告", "page": 15 }
      ],
      "timestamp": "2026-06-11T10:00:05Z"
    }
  ]
}
```

**响应 `404 Not Found`**

```json
{
  "error": "session_not_found",
  "message": "会话不存在"
}
```

**后端实现要点**

- 读取对应 JSONL 文件，解析所有行返回完整会话数据

---

### 2.4 删除会话

删除指定会话及其所有消息。

```
DELETE /api/sessions/{sessionId}
```

**路径参数**

| 参数 | 类型 | 说明 |
|------|------|------|
| `sessionId` | String | 会话 ID |

**响应 `200 OK`**

```json
{
  "success": true
}
```

**响应 `404 Not Found`**

```json
{
  "error": "session_not_found",
  "message": "会话不存在"
}
```

**后端实现要点**

- 删除对应的 JSONL 文件
- 前端在删除当前会话后会跳转回首页

---

### 2.5 发送消息（核心接口 — SSE 流式响应）

用户发送消息后，后端通过智能体系统生成回答，以 SSE 流式返回。

```
POST /api/sessions/{sessionId}/messages
```

**路径参数**

| 参数 | 类型 | 说明 |
|------|------|------|
| `sessionId` | String | 会话 ID |

**请求体**

```json
{
  "content": "请帮我查询2024年第三季度的财务数据",
  "deepThinking": true,
  "fileIds": ["file_001", "file_002"]
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `content` | String | 是（与 fileIds 至少有一个非空） | 用户消息文本 |
| `deepThinking` | Boolean | 否 | 是否启用深度思考模式，默认 `false` |
| `fileIds` | Array\<String\> | 否 | 已上传文件的 ID 列表 |

**响应 `Content-Type: text/event-stream`**

SSE 事件协议定义如下：

**事件 1：`start`** — 标识流开始

```
event: start
data: {"messageId": "msg_003"}
```

**事件 2：`thinking`** — 思考过程片段（仅 `deepThinking=true` 时发送，可多次）

```
event: thinking
data: {"chunk": "让我分析这个问题..."}

event: thinking
data: {"chunk": "首先检索相关文档..."}
```

**事件 3：`thinking_done`** — 思考过程结束

```
event: thinking_done
data: {}
```

**事件 4：`content`** — 回答正文片段（可多次）

```
event: content
data: {"chunk": "## 分析结果\n\n"}

event: content
data: {"chunk": "根据检索到的财务报告数据..."}
```

**事件 5：`sources`** — 引用来源（流结束时一次性返回）

```
event: sources
data: {"sources": [{"doc": "2024年Q3财报", "page": 12, "fileId": "file_001"}, {"doc": "年报摘要", "page": 5, "fileId": null}]}
```

**事件 6：`done`** — 标识流结束

```
event: done
data: {"messageId": "msg_003", "timestamp": "2026-06-11T10:00:15Z"}
```

**错误事件：`error`**

```
event: error
data: {"code": "agent_error", "message": "智能体处理失败，请重试"}
```

**前端状态机**

```
用户点击发送
  → isLoading=true, isStreaming=false      显示"智能体正在分析..."加载动画
  → 收到 start 事件
  → 收到 thinking/content 首个 chunk
  → isLoading=true, isStreaming=true       显示流式文本 + 闪烁光标
  → 持续接收 chunk，拼接 content           打字机效果
  → 收到 done 事件
  → isLoading=false, isStreaming=false     光标消失，显示引用来源
```

**后端实现要点**

1. 将用户消息写入 JSONL 文件
2. 调用智能体系统（LangChain + LangGraph）
3. 智能体流程：
   - 调用检索工具获取相关 JSON 内容
   - 判断上下文长度：< 128K Token 直接回答；≥ 128K Token 先调用初读智能体压缩
   - 回答智能体组织最终答案
   - 如需追问初读智能体，在流式输出中体现为 thinking 事件
4. 将完整的 AI 回复追加写入 JSONL 文件
5. 整个过程中通过 SSE 向前端推送事件

**Nginx 配置注意事项**

SSE 需要 Nginx 关闭缓冲：

```nginx
location /api/sessions/*/messages {
    proxy_pass http://flask_backend;
    proxy_buffering off;
    proxy_cache off;
    proxy_set_header Connection '';
    proxy_http_version 1.1;
    chunked_transfer_encoding off;
}
```

---

### 2.6 文件上传

上传金融文档（PDF、Word、Excel 等），后端接收后进行解析和索引。

```
POST /api/files/upload
Content-Type: multipart/form-data
```

**请求体**

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `file` | File | 是 | 上传的文件 |

**支持的文件类型**

| 扩展名 | MIME 类型 | 说明 |
|--------|----------|------|
| `.pdf` | `application/pdf` | PDF 文档 |
| `.doc` | `application/msword` | Word 旧格式 |
| `.docx` | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | Word 新格式 |
| `.xls` | `application/vnd.ms-excel` | Excel 旧格式 |
| `.xlsx` | `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` | Excel 新格式 |
| `.txt` | `text/plain` | 纯文本 |
| `.csv` | `text/csv` | CSV 数据 |

**响应 `200 OK`**

```json
{
  "fileId": "file_abc123",
  "name": "2024年Q3财报.pdf",
  "size": 5242880,
  "mimeType": "application/pdf",
  "status": "success"
}
```

| `status` 值 | 含义 |
|-------------|------|
| `success` | 上传并解析完成 |
| `processing` | 上传成功，后台正在解析（大文件异步处理） |
| `failed` | 上传成功但解析失败 |

**响应 `400 Bad Request`**

```json
{
  "error": "unsupported_file_type",
  "message": "不支持的文件类型，请上传 PDF/Word/Excel/TXT/CSV 文件"
}
```

**响应 `413 Payload Too Large`**

```json
{
  "error": "file_too_large",
  "message": "文件大小超过限制（最大 50MB）"
}
```

**后端实现要点**

- 保存文件到指定目录，生成 `fileId`
- 调用文档解析 Pipeline：`PDF → 版面检测 → OCR → 表格识别 → 结构化 JSON`
- 将结构化结果存储（写入 JSON 或数据库）
- 小文件同步返回 `success`；大文件返回 `processing`，后台异步处理

---

### 2.7 文件预览/下载（可选）

点击引用来源标签时跳转到原始文档的对应位置。

```
GET /api/files/{fileId}
```

**Query Parameters**（可选）

| 参数 | 类型 | 说明 |
|------|------|------|
| `page` | Number | 跳转到指定页码 |
| `preview` | Boolean | 是否返回预览格式（如 PDF 转图片） |

**响应**

- `preview=false`：返回原始文件二进制流（`Content-Disposition: attachment`）
- `preview=true`：返回文件预览数据（如指定页的渲染图片）

---

### 2.8 查询文件处理状态

大文件上传后异步解析时，前端轮询此接口获取处理进度。

```
GET /api/files/{fileId}/status
```

**响应 `200 OK`**

```json
{
  "fileId": "file_abc123",
  "status": "processing",
  "progress": 65,
  "message": "正在进行表格识别..."
}
```

| `status` 值 | 含义 |
|-------------|------|
| `uploading` | 文件上传中 |
| `processing` | 正在解析（OCR/表格识别等） |
| `success` | 解析完成，可用于问答 |
| `failed` | 解析失败 |

---

### 2.9 中止生成（可选）

用户主动停止正在进行的 AI 回答。

```
POST /api/sessions/{sessionId}/messages/{messageId}/abort
```

**响应 `200 OK`**

```json
{
  "success": true,
  "message": "已中止生成"
}
```

**后端实现要点**

- 向正在运行的智能体任务发送取消信号
- 将已生成的部分内容保存到 JSONL（保留已输出的文本）
- 关闭对应的 SSE 连接

---

## 三、接口总览

| 序号 | 方法 | 端点 | 说明 | 是否流式 |
|------|------|------|------|---------|
| 1 | GET | `/api/sessions` | 获取会话列表 | 否 |
| 2 | POST | `/api/sessions` | 创建会话 + 发送首条消息（合并） | **是（SSE）** |
| 3 | GET | `/api/sessions/{id}` | 获取会话详情（含消息） | 否 |
| 4 | DELETE | `/api/sessions/{id}` | 删除会话 | 否 |
| 5 | POST | `/api/sessions/{id}/messages` | 发送消息（SSE 流式回复） | **是（SSE）** |
| 6 | POST | `/api/files/upload` | 上传文件 | 否 |
| 7 | GET | `/api/files/{fileId}` | 文件预览/下载 | 否 |
| 8 | GET | `/api/files/{fileId}/status` | 查询文件处理状态 | 否 |
| 9 | POST | `/api/sessions/{id}/messages/{msgId}/abort` | 中止 AI 生成 | 否 |

---

## 四、通用约定

### 4.1 请求格式

所有非文件上传的请求使用 `Content-Type: application/json`。

### 4.2 错误响应格式

```json
{
  "error": "error_code",
  "message": "人类可读的错误描述"
}
```

### 4.3 HTTP 状态码

| 状态码 | 含义 |
|--------|------|
| `200` | 成功 |
| `201` | 创建成功 |
| `400` | 请求参数错误 |
| `404` | 资源不存在 |
| `413` | 文件过大 |
| `500` | 服务端内部错误 |

### 4.4 CORS 配置

Flask 后端需配置 CORS 允许前端跨域访问：

```python
from flask_cors import CORS
CORS(app, resources={r"/api/*": {"origins": "*"}})
```

### 4.5 会话存储格式（JSONL）

每个会话对应一个 `.jsonl` 文件，每行为一个 JSON 对象：

```jsonl
{"type":"session","id":"sess_abc123","title":"查询财务数据","createdAt":"2026-06-11T10:00:00Z"}
{"type":"message","id":"msg_001","role":"user","content":"...","deepThinking":false,"files":[],"timestamp":"..."}
{"type":"message","id":"msg_002","role":"assistant","content":"...","thinkingProcess":null,"sources":[...],"timestamp":"..."}
```

---

## 五、智能体系统对接说明

### 5.1 架构

```
用户消息
  ↓
Flask API 层
  ↓
LangGraph 编排
  ├── 检索工具 → 相关 JSON 内容
  ├── Token 计数判断
  │     ├── < 128K → 直接作为上下文
  │     └── ≥ 128K → 调用初读智能体压缩
  ├── 回答智能体生成答案
  └── （可选）追问初读智能体补充信息
  ↓
SSE 流式推送给前端
```

### 5.2 初读智能体输出规范

当上下文 ≥ 128K Token 时，初读智能体应输出结构化结果：

| 字段 | 说明 |
|------|------|
| 文档摘要 | 整体内容概述 |
| 核心事实 | 提取的重要事实和结论 |
| 关键实体 | 人物、机构、产品、时间等实体 |
| 证据索引 | 信息来源位置（章节、页码） |

### 5.3 流式输出与智能体的映射

| SSE 事件 | 对应智能体阶段 |
|----------|---------------|
| `start` | 智能体系统开始处理 |
| `thinking` | 初读智能体阅读/压缩文档，或回答智能体向初读智能体追问 |
| `content` | 回答智能体生成最终答案 |
| `sources` | 检索工具返回的来源信息汇总 |
| `done` | 智能体系统处理完毕 |
