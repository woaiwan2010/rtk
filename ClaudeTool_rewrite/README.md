# Claude Tool

基于 MCP（Model Context Protocol）的 VS Code Copilot 交互式反馈工具，实现一次 Premium Request 内无限轮对话。

---

## 目录

- [项目概述](#项目概述)
- [架构总览](#架构总览)
- [模块详解](#模块详解)
- [双模式运行机制](#双模式运行机制)
- [省配额模式 — 核心原理](#省配额模式--核心原理)
- [IPC 进程间通信](#ipc-进程间通信)
- [许可证验证体系](#许可证验证体系)
- [自动更新机制](#自动更新机制)
- [技术栈](#技术栈)
- [目录结构](#目录结构)

---

## 项目概述

Claude Tool 的核心目标是：**在 VS Code Copilot Chat 中实现无限轮对话，同时尽可能减少 Premium Request 的消耗。**

### 问题背景

VS Code Copilot Chat 基于 Premium Request 配额计费：
- 用户每发送一条消息，消耗一个 Request
- AI 回复后，对话上下文累积在 Request 内
- 一旦上下文溢出或对话结束，需要新 Request 继续
- `runSubagent`、`semantic_search`、内联补全等后台行为都会消耗配额

### 解决方案

Claude Tool 通过三个维度解决这个问题：

```
┌─────────────────────────────────────────────────────────┐
│                   Premium Request                        │
│                                                          │
│  User ──► Copilot Chat ──► AI Agent                     │
│              │                     │                     │
│              │         调用 MCP Tool                     │
│              │         interactive_feedback              │
│              │                     │                     │
│              │         ┌───────────▼────────────┐        │
│              │         │   Claude Tool GUI       │        │
│              │         │                         │        │
│              │         │  用户输入下一步指示       │        │
│              │         │  AI 再次调用 MCP Tool    │        │
│              │         │  ...循环...              │        │
│              │         └─────────────────────────┘        │
│                                                          │
│  整个循环在 1 个 Request 内完成                             │
└─────────────────────────────────────────────────────────┘
```

1. **MCP Tool 循环** — AI 每完成一步就调用 `interactive_feedback` 工具，用户通过 GUI 反馈下一步指示，AI 继续执行，全部在同一个 Request 内完成
2. **省配额模式** — 禁用 Copilot 的 11 项后台消耗功能，防止配额被后台行为静默消耗
3. **上下文压缩** — 随对话轮次增加，逐步压缩 summary 长度，延缓上下文溢出

---

## 架构总览

```
┌──────────────────────────────────────────────────────────────┐
│                        系统架构图                              │
│                                                              │
│  ┌──────────────┐    stdio    ┌──────────────────────┐       │
│  │              │◄───────────►│                      │       │
│  │  VS Code     │   MCP协议    │   MCP Server         │       │
│  │  Copilot     │             │   (mcp_server.py)    │       │
│  │  Chat        │             │                      │       │
│  │              │             │   interactive_feedback│       │
│  └──────┬───────┘             │   get_system_info    │       │
│         │                     └──────┬───────────────┘       │
│         │                            │                       │
│         │ 写入 Copilot 指令           │ 调用                  │
│         │ (vscode_config.py)         ▼                       │
│         │                     ┌──────────────────────┐       │
│         │                     │   GUI Manager         │       │
│         │                     │   (gui_manager.py)    │       │
│         │                     │                      │       │
│         │                     │   Qt Signal/Slot      │       │
│         │                     │   线程桥接             │       │
│         │                     └──────┬───────────────┘       │
│         │                            │                       │
│         │                            ▼                       │
│         │                     ┌──────────────────────┐       │
│         │                     │  FeedbackWindow       │       │
│         │                     │  (feedback_window.py) │       │
│         │                     │                      │       │
│         │                     │  PyQt5 聊天界面        │       │
│         │                     │  截图 / 图片附件       │       │
│         │                     └──────────────────────┘       │
│         │                                                    │
│         │  可选：IPC 跨进程模式                                │
│         │  ┌─────────────┐   TCP:19788   ┌─────────────┐    │
│         │  │ MCP 进程     │◄─────────────►│ GUI 进程     │    │
│         │  │ (ipc_bridge) │  JSON+长度前缀 │ (ipc_bridge) │    │
│         │  └─────────────┘               └─────────────┘    │
└──────────────────────────────────────────────────────────────┘
```

### 线程模型

```
┌────────────────────────────────────────────────────────┐
│  进程                                                   │
│                                                         │
│  ┌─── Main Thread ──────────────────────────────────┐  │
│  │  Qt Event Loop (QApplication.exec_())             │  │
│  │  ├── FeedbackWindow (GUI 渲染、事件处理)           │  │
│  │  ├── QTimer (倒计时、延迟任务)                      │  │
│  │  └── Signal/Slot (线程安全的 UI 更新)               │  │
│  └──────────────────────────────────────────────────┘  │
│                          ▲                               │
│                     pyqtSignal                           │
│                          │                               │
│  ┌─── MCP Thread ────┐  │  ┌─── Background Threads ──┐ │
│  │ FastMCP stdio     │  │  │ HeartbeatThread         │ │
│  │ interactive_      │──┘  │ (15分钟心跳)              │ │
│  │ feedback handler  │     │                          │ │
│  │                   │     │ Update check thread     │ │
│  │ request_feedback()│     │ License verify thread   │ │
│  │ → Event.wait()    │     └──────────────────────────┘ │
│  └───────────────────┘                                  │
│                                                         │
│  ┌─── IPC Thread ─────────────────────────────────────┐ │
│  │  TCP Server (accept_loop)                          │ │
│  │  处理来自 MCP 进程的远程反馈请求                       │ │
│  └────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

**关键设计**：MCP 子线程调用 `request_feedback()` → 通过 `pyqtSignal` 通知主线程显示窗口 → 子线程通过 `threading.Event.wait()` 阻塞等待 → 用户提交后主线程 `Event.set()` → 子线程解除阻塞，返回结果给 MCP。

---

## 模块详解

### 入口与调度 — `main.py`

```
launcher.py
  └── src/main.py
        ├── main()              # 根据 --mcp 参数分发
        ├── run_standalone_mode()  # 双击启动：GUI + IPC Server + VS Code 配置
        └── run_mcp_mode()        # MCP 模式：MCP Server + GUI
```

启动顺序：

1. 反篡改初始化（`anti_tamper.initialize()`）
2. 后台检查更新
3. 快速本地许可证验证（`_fast_local_verify()`）
4. 视验证结果决定是否弹出激活对话框
5. 进入对应模式的事件循环

### MCP 服务器 — `mcp_server.py`

注册两个 MCP Tool：

| Tool | 用途 | 调用方 |
|------|------|--------|
| `interactive_feedback` | AI 汇报工作 → 用户反馈 → 循环 | Copilot Agent |
| `get_system_info` | 返回平台/Qt/远程环境信息 | Copilot Agent |

`interactive_feedback` 每次调用维护的会话状态：

```python
state = {
    "turn_count": 0,           # 当前轮次
    "start_time": ...,,         # 会话开始时间
    "total_summary_chars": 0,   # summary 累计字符
    "total_feedback_chars": 0,  # feedback 累计字符
    "quota_saving_enabled": "", # 省配额模式是否已激活
}
```

### GUI 管理 — `gui_manager.py`

核心职责是线程桥接——MCP 子线程不能直接操作 Qt UI：

```
MCP Thread                    Main Thread
    │                              │
    │  self._feedback_event.clear()│
    │  signals.show_feedback_      │
    │    request.emit(summary,     │
    │    project_dir)  ──────────► │ window.show_ai_message()
    │                              │
    │  self._feedback_event.wait() │  ← 阻塞
    │         ...                  │  用户输入...
    │         ...                  │
    │  ◄───────────────────────────│ _on_feedback_received()
    │                              │   self._feedback_event.set()
    │  return result               │
```

### 反馈窗口 — `feedback_window.py`（1072 行，最大模块）

核心 UI 组件：

```
┌─────────────────────────────────────────────────────────┐
│ #topBar                                                  │
│  Claude Tool   ● 已启用  🔑剩余30天  续费   售后QQ: ...   │
├────────────────────────────┬────────────────────────────┤
│ #aiPanel                   │ #inputPanel                │
│ ┌─ #aiPanelHeader ────────┐│┌─ #inputHeader ───────────┐│
│ │ 🤖 AI回复:  − 14px +    │││ ✏️ 请输入请求:           ││
│ ├─────────────────────────┤│├──────────────────────────┤│
│ │ 🔍 搜索 | 搜索 | 全部   │││                          ││
│ ├─────────────────────────┤││  #inputArea              ││
│ │                          │││  (QPlainTextEdit)        ││
│ │  #aiMessageArea          │││                          ││
│ │  暗色代码主题             │││                          ││
│ │  (#1e1e2e / #cdd6f4)    │││  💡 Enter换行|Ctrl+Enter ││
│ │                          ││├──────────────────────────┤│
│ │  ── 🤖 2025-01-01 ──    │││ 📎附件: 截图 粘贴 选择   ││
│ │  AI 回复内容...          ││├──────────────────────────┤│
│ │                          │││            🚀 发送请求   ││
│ │  👤 [时间] 用户反馈:     ││└──────────────────────────┘│
│ │  用户输入内容...         ││                            │
│ │                          ││                            │
│ └─────────────────────────┘│                            │
├────────────────────────────┴────────────────────────────┤
│ #bottomBar                                               │
│  🔵 V1.4.3                    📊 今日: 15              │
└─────────────────────────────────────────────────────────┘
```

截图功能 (`_ScreenshotSelector`)：全屏 QWidget 叠加层，捕获屏幕截图，用户拖拽框选区域，通过 `QPainter` 绘制暗色遮罩和选中高亮。

---

## 双模式运行机制

```
                    ┌───────────┐
                    │ launcher  │
                    └─────┬─────┘
                          │
                    ┌─────▼─────┐
                    │   main()  │
                    └─────┬─────┘
                          │
               ┌──────────┼──────────┐
               │ --mcp?   │          │ no
               ▼          │          ▼
        ┌──────────────┐  │  ┌───────────────────┐
        │  MCP Mode    │  │  │  Standalone Mode   │
        │              │  │  │                    │
        │ 检查已有GUI  │  │  │ 创建 QApplication  │
        │    │         │  │  │ 创建 GUIManager    │
        │    ├──Yes──► │  │  │ 创建 IPCServer     │
        │    │ Remote  │  │  │ 启动 IPC 监听      │
        │    │ Mode    │  │  │ 延迟配置 VS Code   │
        │    │(IPC转发)│  │  │ 运行 Qt 事件循环   │
        │    │         │  │  │                    │
        │    └──No──►  │  │  └───────────────────┘
        │    Local GUI │  │
        │    + MCP线程 │  │
        └──────────────┘  │
```

**Standalone 模式**（双击 exe）：
- 创建 GUI + IPC Server，监听 `127.0.0.1:19788`
- 自动配置 VS Code 的 `mcp.json` 和 `settings.json`
- VS Code 启动 MCP 进程后，MCP 进程通过 IPC 连接到此 GUI

**MCP 模式**（VS Code 自动启动，`--mcp` 参数）：
- 检测是否已有 Standalone GUI 在运行（`IPCClient.is_server_running()`）
- 有 → 使用 `RemoteGUIManager` 通过 IPC 转发反馈请求
- 没有 → 启动自己的 GUI + MCP Server 在同一进程

---

## 省配额模式 — 核心原理

这是整个项目中最重要的功能之一。省配额模式的目标是：**将 Premium Request 的消耗降到最低，让一个 Request 支撑尽可能多的对话轮次。**

### 为什么需要省配额模式？

Copilot Chat 的 Premium Request 消耗来源不仅仅是用户主动发的消息：

```
┌─────────────────────────────────────────────────────┐
│           Copilot Premium Request 消耗来源            │
│                                                      │
│  ┌──────────────┐  用户主动消息（不可避免）            │
│  │  User Chat   │  每条消息 = 1 Request               │
│  └──────────────┘                                    │
│                                                      │
│  ┌──────────────┐  后台 Agent（静默消耗）              │
│  │  Background  │  Copilot 后台自动执行任务             │
│  │  Agent       │  backgroundAgent.enabled = true     │
│  └──────────────┘  → 每个 Agent 循环 = 1 Request      │
│                                                      │
│  ┌──────────────┐  内联补全（静默消耗）                │
│  │  Inline      │  编辑器中的代码自动补全               │
│  │  Suggestions │  inlineSuggest.enabled = true        │
│  └──────────────┘  → 某些场景下触发模型调用             │
│                                                      │
│  ┌──────────────┐  Next Edit Suggestions（静默消耗）   │
│  │  NES         │  编辑器中的预测性编辑建议             │
│  │              │  nextEditSuggestions.enabled = true   │
│  └──────────────┘  → 每次建议 = 模型推理               │
│                                                      │
│  ┌──────────────┐  Code Actions（静默消耗）            │
│  │  Code        │  代码修复、重构建议                   │
│  │  Actions     │  editor.enableCodeActions = true     │
│  └──────────────┘  → 触发额外的模型调用                 │
│                                                      │
│  ┌──────────────┐  Embeddings / Code Search            │
│  │  Workspace   │  工作区索引和代码搜索                 │
│  │  Search      │  enableEmbeddingsSearch = true        │
│  └──────────────┘  → 后台构建和维护索引                 │
└─────────────────────────────────────────────────────┘
```

这些后台功能在用户不感知的情况下消耗 Premium Request。当用户只想要"一个 Request 内无限对话"时，这些后台消耗是完全浪费的。

### 实现机制

省配额模式通过**修改 VS Code 的 `settings.json` 文件**，将 11 项 Copilot 功能强制设为 `false`：

```python
_QUOTA_SAVING_SETTINGS = (
    # ──── 后台 Agent ────
    "github.copilot.chat.backgroundAgent.enabled",       # 后台自主代理
    # ──── 工作区索引和搜索 ────
    "github.copilot.chat.workspace.enableEmbeddingsSearch",  # 向量嵌入搜索
    "github.copilot.chat.workspace.enableCodeSearch",        # 代码搜索
    "github.copilot.chat.workspace.enableFullWorkspace",     # 完整工作区索引
    # ──── 编辑器内联补全 ────
    "editor.inlineSuggest.enabled",                      # 通用内联建议
    "github.copilot.editor.enableAutoCompletions",       # Copilot 自动补全
    "github.copilot.nextEditSuggestions.enabled",         # Next Edit Suggestions
    # ──── 代码操作 ────
    "github.copilot.editor.enableCodeActions",           # Copilot 代码操作
    "github.copilot.renameSuggestions.triggerAutomatically",  # 重命名建议
    # ──── 审查相关 ────
    "github.copilot.chat.reviewAgent.enabled",           # 代码审查 Agent
    "github.copilot.chat.reviewSelection.enabled",       # 选区审查
)
```

#### 启用流程

```
enable_quota_saving_mode()
        │
        ▼
读取 VS Code settings.json
        │
        ▼
备份原始值到 ~/.claude-tool/quota_settings_backup.json
  ┌─────────────────────────────────────────────────┐
  │  backup = {                                      │
  │    "github.copilot.chat.backgroundAgent.enabled":│
  │        "__NOT_SET__",  ← 原来不存在这个键        │
  │    "editor.inlineSuggest.enabled":               │
  │        true,          ← 原来是 true              │
  │    ...                                           │
  │  }                                               │
  └─────────────────────────────────────────────────┘
        │
        ▼
将所有 11 项设为 false，写回 settings.json
        │
        ▼
VS Code 热加载配置，后台功能立即停止
```

关键设计：
- `__NOT_SET__` 标记：记录原来就不存在的键，恢复时直接删除而非设回 false
- 备份文件 `quota_settings_backup.json` 作为恢复依据

#### 触发时机（三处）

```python
# 1. FeedbackWindow 构造时 — 确保省配额模式始终开启
def _ensure_quota_saving_enabled(self):
    if not vscode_config.is_quota_saving_active():
        vscode_config.enable_quota_saving_mode(None)

# 2. interactive_feedback 首次调用时 — MCP Tool 层面自动激活
@server.tool()
def interactive_feedback(...):
    if not state.get("quota_saving_enabled"):
        from src.vscode_config import enable_quota_saving_mode
        ok, msg = enable_quota_saving_mode(None)
        if ok:
            state["quota_saving_enabled"] = "yes"

# 3. 进程退出时 — atexit 注册恢复
def _cleanup_quota_saving():
    if state.get("quota_saving_enabled"):
        disable_quota_saving_mode()
atexit.register(_cleanup_quota_saving)
```

#### 恢复流程

```
disable_quota_saving_mode()
        │
        ▼
读取 quota_settings_backup.json
        │
        ▼
遍历备份中的每个键值对
        │
        ├── 值 == "__NOT_SET__" → 从 settings.json 中删除该键
        └── 值 != "__NOT_SET__" → 恢复该键的原始值到 settings.json
        │
        ▼
删除备份文件
        │
        ▼
VS Code 热加载，功能恢复
```

### 省配额模式的完整数据流

```
时间线：
──────────────────────────────────────────────────────────►

t=0s    t=200ms        t=5s              t=60min         t=exit
 │       │              │                  │               │
 ▼       ▼              ▼                  ▼               ▼
启动    Qt初始化      首次MCP调用        持续运行          退出
 │       │              │                  │               │
 │   ┌───▼──────┐   ┌───▼──────────┐   ┌──▼──┐     ┌────▼────┐
 │   │_ensure_  │   │interactive_  │   │持续 │     │atexit   │
 │   │quota_    │   │feedback()    │   │保持 │     │_cleanup_│
 │   │saving_   │   │              │   │开启 │     │quota_   │
 │   │enabled() │   │自动启用省配额 │   │     │     │saving() │
 │   │          │   │模式          │   │     │     │         │
 │   │检查并启用│   │              │   │     │     │恢复原始 │
 │   └──────────┘   └──────────────┘   └─────┘     │VS Code  │
 │                                                  │设置     │
 │       VS Code settings.json 变化：                └─────────┘
 │       ┌──────────────────────────────────┐
 │       │ backgroundAgent: true → false    │
 │       │ inlineSuggest:  true → false     │
t=0     │ nextEditSugg:   true → false      │         t=exit
 │       │ ...11项全部关闭                   │          │
 │       └──────────────────────────────────┘          │
 │                                                    ▼
 │       VS Code settings.json 恢复：
 │       ┌──────────────────────────────────┐
 │       │ backgroundAgent: false → 删除    │  (原来是 __NOT_SET__)
 │       │ inlineSuggest:  false → true     │  (恢复原值)
 │       │ nextEditSugg:   false → true     │  (恢复原值)
 │       │ ...恢复原始状态                    │
 │       └──────────────────────────────────┘
```

### 上下文压缩 — 延长 Request 生命周期的第二道防线

省配额模式阻止了**后台消耗**，但用户的对话本身也会让上下文窗口逐渐填满。上下文压缩通过控制 `summary` 参数的长度来延缓溢出：

```
对话轮次     │  压缩级别     │  summary 上限    │  触发条件
─────────────┼──────────────┼─────────────────┼──────────────────
1-9          │  无          │  2000 字符       │  正常
10-14        │  温和提示    │  2000 字符       │  turn >= 10
15-24        │  警告        │  300 字符        │  turn >= 15
25+ 或       │  强制        │  200 字符        │  turn >= 25 或
est_tokens   │              │                  │  est_tokens >= 35000
>= 35000     │              │                  │
```

压缩指令作为 MCP Tool 返回值的一部分注入到对话上下文中：

```python
result.append(TextContent(type="text", text=compress_instruction))
```

这使 AI Agent 在下一轮调用 `interactive_feedback` 时，会看到压缩指令并按要求精简 summary。

---

## IPC 进程间通信

当 Standalone GUI 和 MCP Server 运行在不同进程时，通过 TCP + 长度前缀 JSON 协议通信。

### 协议格式

```
┌──────────────┬─────────────────────┐
│  4 bytes     │  N bytes            │
│  Big-endian  │  UTF-8 JSON body    │
│  uint32 长度  │                     │
└──────────────┴─────────────────────┘
```

### 消息类型

| Type | 方向 | 内容 | 用途 |
|------|------|------|------|
| `ping` | Client → Server | `{type: "ping"}` | 检测 GUI 是否运行 |
| `request_feedback` | Client → Server | `{type, summary, project_dir}` | 请求用户反馈 |
| `response` | Server → Client | `{type, text, images}` | 返回反馈结果 |
| `error` | 双向 | `{type, message}` | 错误消息 |

### 端口发现

GUI 进程启动时将端口号写入 `~/.claude-tool/ipc.port` 文件，MCP 进程读取该文件获取端口。

---

## 许可证验证体系

### 分层验证策略

```
┌─────────────────────────────────────────────────┐
│  第一层：快速本地验证（0ms，无网络）               │
│  _fast_local_verify()                            │
│  ├── 读取 ~/.claude-tool/license.json            │
│  ├── 验证 machineId 匹配                         │
│  ├── 检查 expiresAt 未过期                        │
│  └── 通过 → 直接放行，不阻塞启动                   │
│                                                  │
│  第二层：网络验证（异步，非阻塞）                   │
│  license_client.verify()                         │
│  ├── POST /api/client/verify {machineId}         │
│  ├── HMAC-SHA256 签名                            │
│  ├── 成功 → 更新本地缓存                          │
│  ├── 401 → 尝试用保存的激活码自动重新激活           │
│  └── 网络失败 → 检查本地缓存是否在24h宽限期内       │
│                                                  │
│  第三层：心跳监控（15分钟间隔）                     │
│  HeartbeatThread._run()                          │
│  ├── POST /api/client/heartbeat {machineId}      │
│  ├── 检测到过期 → 弹出续费对话框                    │
│  └── license_expired_signal → 禁用输入功能        │
└─────────────────────────────────────────────────┘
```

### 请求签名

每个 API 请求都携带 HMAC-SHA256 签名头：

```
X-Timestamp:  毫秒时间戳
X-Nonce:      UUID 随机串
X-Signature:  HMAC-SHA256(SECRET, timestamp+nonce+body)
X-Client-Version: 1.4.3
```

### 本地缓存安全

许可证数据使用 `anti_tamper.py` 签名保护：

```
写入流程：
  data → sign_license_data(data) → 附加 _sig 字段 → 写入 JSON

读取流程：
  JSON → 弹出 _sig → verify_license_signature(data, sig)
       → 签名不匹配 → 清除本地缓存 → 视为未激活

签名算法：
  SHA256(json.dumps(data, sort_keys=True) + SIGN_SECRET)
```

时间回拨检测：记录 `_last_check_time`，如果当前时间比上次检查时间早超过 5 分钟，视为篡改。

### 离线授权码生成器 — `license_generator.py`

用于生成离线可用的授权文件，无需服务端参与。

#### 使用方式

```bash
# 为全新电脑生成授权（推荐）— 自动创建 .machine_id + license.json
python license_generator.py --new -d 30 -u d           # 30天
python license_generator.py --new -d 6 -u m            # 6个月
python license_generator.py --new -d 1 -u y -o ./out   # 1年，输出到 ./out

# 为已有机器生成授权 — 需提供目标机器的 machine_id
python license_generator.py <machine_id> -d 30 -u d
```

#### 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `machine_id` | 目标机器ID（省略时需配合 `--new`） | — |
| `-n / --new` | 为新电脑生成（自动创建 machine_id） | false |
| `-d / --duration` | 有效期数量 | 30 |
| `-u / --unit` | 时间单位：`d`=天 `m`=月 `y`=年 | d |
| `-o / --output` | 输出目录 | 当前目录 |

#### 部署方法

将生成的文件复制到目标电脑的 `~/.claude-tool/` 目录：

```
~/.claude-tool/
├── .machine_id      ← --new 模式生成
└── license.json     ← 授权信息（含签名）
```

> **注意**：使用 `--new` 模式时必须同时复制 `.machine_id` 和 `license.json`，否则机器ID不匹配会导致验证失败。

---

## 自动更新机制

```
check_update()
    │
    ▼
GET /api/public/version?current=1.4.3
    │
    ├── 无更新 → 返回
    ├── 可选更新 → 日志提示
    └── 强制更新 → show_update_dialog()
                       │
                       ▼
                  ┌─ UpdateDialog ─┐
                  │  显示版本信息   │
                  │  下载进度条     │
                  │  "立即升级"按钮 │
                  └───────┬────────┘
                          │
                    download_update()
                    下载到 %TEMP%/claude-tool-update/
                          │
                          ▼
                    apply_update()
                    生成 claude_tool_update.bat:
                    ┌──────────────────────────────────┐
                    │ chcp 65001                        │
                    │ :wait                             │
                    │   tasklist /FI "PID eq {pid}"     │
                    │   if found → timeout 1s → goto    │
                    │ copy /Y new.exe current.exe       │
                    │ start "" current.exe              │
                    │ rd /s /q temp_dir                 │
                    │ del /Q %0                         │
                    └──────────────────────────────────┘
                    → subprocess.Popen(cmd /c bat)
                    → sys.exit(0)
```

Windows 下运行中的 exe 无法直接替换，因此通过批处理脚本等待当前进程退出后执行替换。

---

## 技术栈

| 组件 | 技术 |
|------|------|
| GUI 框架 | PyQt5 |
| MCP 协议 | `mcp` 库 (FastMCP) |
| IPC 通信 | TCP socket + struct (长度前缀) |
| HTTP 客户端 | `urllib.request` |
| 数据序列化 | JSON |
| 签名算法 | HMAC-SHA256 |
| 截图 | `QScreen.grabWindow()` + 自定义选区 Widget |
| 打包 | PyInstaller |
| Python 版本 | 3.13 |

---

## 目录结构

```
ClaudeTool_rewrite/
├── launcher.py                  # 启动引导，异常捕获和崩溃日志
├── license_generator.py         # 离线授权码生成器
├── src/
│   ├── __init__.py              # 包标识
│   ├── main.py                  # 入口文件，双模式调度
│   ├── mcp_server.py            # MCP 服务器，注册 Tool
│   ├── feedback_window.py       # 主聊天界面（PyQt5）
│   ├── gui_manager.py           # GUI 线程桥接（Signal/Slot ↔ Event）
│   ├── ipc_bridge.py            # 进程间通信（TCP + JSON）
│   ├── vscode_config.py         # VS Code 配置管理 + 省配额模式
│   ├── license_client.py        # 许可证验证客户端
│   ├── activation_window.py     # 激活码输入对话框
│   ├── anti_tamper.py           # 反篡改保护（签名/时间检查）
│   ├── auto_updater.py          # 自动更新（下载+批处理替换）
│   ├── auto_clicker.py          # 自动点击 VS Code 按钮
│   ├── setup_window.py          # 首次设置窗口
│   ├── notification.py          # 通知提示音（WAV 生成/播放）
│   └── styles.py                # QSS 样式定义
└── README.md                    # 本文件
```

---

## 省配额模式总结

省配额模式的本质是：**用一份精心设计的 VS Code 配置变更，堵住 Copilot 所有不在用户控制范围内的 Premium Request 消耗通道，将配额消耗的主动权完全交给用户通过 MCP Tool 循环来掌控。**

它通过三层机制协同工作：

```
┌─────────────────────────────────────────────────────────┐
│  Layer 1: 配置层                                        │
│  vscode_config.py → disable 11 Copilot background       │
│  features in VS Code settings.json                      │
│  效果：阻止后台消耗                                       │
├─────────────────────────────────────────────────────────┤
│  Layer 2: 指令层                                        │
│  COPILOT_INSTRUCTION_TEXT → 禁止 runSubagent 等          │
│  额外消耗配额的行为                                       │
│  效果：控制 AI Agent 行为                                 │
├─────────────────────────────────────────────────────────┤
│  Layer 3: 上下文层                                       │
│  _build_compress_instruction() → 逐级压缩 summary        │
│  温和 → 警告 → 强制（200 字符上限）                       │
│  效果：延缓上下文溢出，延长单个 Request 生命周期            │
└─────────────────────────────────────────────────────────┘
```

三层共同作用，使一个 Premium Request 可以支撑 25+ 轮有效对话。
