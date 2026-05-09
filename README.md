# 任务调度器服务

这是一个基于 Python 标准库实现的轻量 HTTP 服务，用于登记定时任务（cron 风格）、
查看任务列表、按需手动触发，并把每次触发记录到运行历史中。它覆盖了任务调度服务里
最常见的一条骨架链路：录入 job、计算 next_run、手动 trigger、查 run 历史。

项目刻意没有真的在后台 exec command，trigger 时只生成一条 `Run` 记录用于演示，
方便后续 Prompt 任务把后台执行、超时、失败模拟、@daily 别名、`/metrics` 等扩展上去。
HTTP 服务使用 `http.server`，cron 解析、模型、路由、测试都用标准库，没有第三方依赖。

## 功能概览

- 创建定时任务：校验 5 字段 cron、name、command；创建后立即算出 `next_run`。
- 列出全部任务，按 `created_at` 稳定排序。
- 查看单个任务详情。
- 手动触发任务：写一条 `Run` 记录，更新 `last_run` / `last_status`，并刷新 `next_run`。
- 查询运行历史，可按 `job_id` 过滤，按 `started_at` 倒序。
- Docker 构建阶段会运行测试，并把容器内 `/app` 初始化为干净 Git 仓库。

## 项目结构

```text
.
├── Dockerfile
├── README.md
├── environment_notes.md
├── pyproject.toml
├── task_scheduler
│   ├── __init__.py
│   ├── cron.py        # 5 字段 cron 解析、next_after 计算、CronUnreachable
│   ├── router.py      # HTTP 路由、JSON 请求读取和响应输出
│   ├── server.py      # 服务入口、端口监听和访问日志
│   └── store.py       # Job/Run 模型、字段校验、内存存储和触发逻辑
└── tests
    ├── test_cron.py
    ├── test_router.py
    └── test_store.py
```

## 数据模型

`POST /jobs` 接收一个 job 对象：

```json
{
  "name": "daily-report",
  "cron": "0 9 * * *",
  "command": "echo daily-report",
  "enabled": true
}
```

字段说明：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `name` | string | 是 | 1-80 字符，需匹配 `[A-Za-z0-9][A-Za-z0-9_-]{0,79}` |
| `cron` | string | 是 | 5 字段 cron 表达式，详见下方 cron 章节 |
| `command` | string | 是 | 任务命令，最多 200 字符；当前 trigger 不会真的执行 |
| `enabled` | boolean | 否 | 默认 `true`；非布尔值会被拒绝 |

响应里的 job 还会带上：

| 字段 | 说明 |
| --- | --- |
| `id` | UUID，由服务端生成 |
| `next_run` | 下一次匹配时刻（ISO 8601 + `Z`） |
| `last_run` | 上次手动 trigger 时间，未触发为 `null` |
| `last_status` | 上次结果，当前总是 `success`（失败模拟在 Prompt 任务里扩展） |
| `created_at` | 创建时间（ISO 8601 + `Z`） |

`Run` 对象（`POST /jobs/{id}/trigger` 与 `GET /runs` 的元素）：

```json
{
  "id": "uuid",
  "job_id": "uuid",
  "started_at": "2026-05-09T05:00:00Z",
  "finished_at": "2026-05-09T05:00:00Z",
  "status": "success",
  "duration_ms": 50,
  "output": "executed: echo daily-report"
}
```

## HTTP 端点

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 健康检查，返回 `{"ok":true}` |
| GET | `/jobs` | 返回全部 job，按 `created_at` 稳定排序 |
| POST | `/jobs` | 创建 job，校验 cron / name / command，201 + `{"job":{...}}` |
| GET | `/jobs/{id}` | 单个 job，未找到返 404 |
| POST | `/jobs/{id}/trigger` | 手动触发，写一条 `Run`，更新 `last_run` / `last_status`，200 + `{"run":{...}}` |
| GET | `/runs` | 返回全部 run，按 `started_at` 倒序 |
| GET | `/runs?job_id=<id>` | 仅返回该 job 的 run |

错误响应统一使用 JSON：

```json
{"error":"cron must have 5 fields, got 3"}
```

## Cron 解析

支持 5 字段 `minute hour day-of-month month day-of-week`，每字段允许：

- `*`：全范围
- `整数`：单值（必须在范围内）
- `*/n`：步长（n>0；`*/0` 当前不会被早校验，会让 `range()` 自然报错被包成错误响应）
- `a-b`：范围
- `a,b,c`：列表

不支持 `@daily` / `@hourly` 等别名（Prompt 任务里有一条会要求扩展）。

`next_after(now, expr)`：从「下一分钟整点」开始，最多扫描 5000 分钟（约 3.5 天）。
对永远不可达的 cron（例如 `30 2 31 2 *` —— 二月没有 31 号）会抛 `CronUnreachable`。

## 默认 fixture

容器启动时 `create_default_store()` 会预置两个 job：

| name | cron | command |
| --- | --- | --- |
| `daily-report` | `0 9 * * *` | `echo daily-report` |
| `every-5min-cleanup` | `*/5 * * * *` | `echo cleanup` |

## 本地开发

本机需要 Python 3.11 或更高版本。项目只使用标准库，因此不需要安装依赖。

运行测试：

```bash
python -m unittest discover -s tests
```

启动服务：

```bash
python -m task_scheduler.server
```

默认监听 `0.0.0.0:8793`，可以通过 `PORT` 覆盖：

```bash
PORT=8893 python -m task_scheduler.server
```

## 请求示例

健康检查：

```bash
curl http://127.0.0.1:8793/health
```

查看默认 job：

```bash
curl http://127.0.0.1:8793/jobs
```

创建一个新 job：

```bash
curl -X POST http://127.0.0.1:8793/jobs \
  -H 'content-type: application/json' \
  -d '{"name":"qc-job","cron":"*/5 * * * *","command":"echo qc"}'
```

手动触发（用上一步返回的 `id` 替换 `<id>`）：

```bash
curl -X POST http://127.0.0.1:8793/jobs/<id>/trigger
```

查询该 job 的运行历史：

```bash
curl "http://127.0.0.1:8793/runs?job_id=<id>"
```

## Docker 环境

确保 Docker Desktop 已启动。项目不依赖额外编排工具，使用单镜像命令即可完成验证。

构建镜像：

```bash
docker build -t task-scheduler-py .
```

启动 HTTP 服务：

```bash
docker run --rm -p 8793:8793 task-scheduler-py
```

服务启动后，在另一个终端验证健康检查：

```bash
curl http://127.0.0.1:8793/health
```

预期响应：

```json
{"ok":true}
```

运行容器内测试：

```bash
docker run --rm task-scheduler-py python -m unittest discover -s tests
```

验证容器工作目录：

```bash
docker run --rm task-scheduler-py pwd
```

预期输出：

```text
/app
```

验证容器内初始 Git 工作区：

```bash
docker run --rm task-scheduler-py git status --short
```

预期没有任何输出，表示容器内 `/app` 是干净的初始仓库。

## 常见问题

### 为什么 trigger 不会真的运行 command？

当前实现刻意把 trigger 简化为「写一条 Run 记录、更新 last_run/last_status」，
不真的 `subprocess.run`。这样可以让标注 Prompt 在「加超时」「加失败模拟」「接 subprocess」
等方向上保留扩展空间，也避免容器内随机 exec 任意命令带来的安全顾虑。

### 为什么 next_run 用字符串而不是时间戳？

字符串 ISO 8601 在跨语言客户端里更稳定可读。如果前端要 epoch ms，可以参考
对应 Prompt 任务在响应里追加一个 `next_run_ms` 字段。

### 为什么没有持久化？

当前实现使用进程内内存存储，重启后会重新加载默认 fixture。这个取舍让项目保持轻量，
后续可以把 `JobStore` 替换为 JSON 文件、SQLite 或外部服务。
