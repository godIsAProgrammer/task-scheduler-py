# 环境说明

- 项目语言：Python 3.11+
- Docker 基础镜像：`python:3.12`
- 容器工作目录：`/app`
- 构建时会把项目根目录的仓库文件复制到 `/app`
- 项目只使用 Python 标准库，因此不需要安装第三方依赖
- 默认启动命令：`python -m task_scheduler.server`，监听 `0.0.0.0:8793`，可用 `PORT` 环境变量覆盖
- 默认验证命令：`python -m unittest discover -s tests`
- HTTP 端点：`GET /health`、`GET /jobs`、`POST /jobs`、`GET /jobs/{id}`、`POST /jobs/{id}/trigger`、`GET /runs`
- 默认 fixture：`daily-report`（cron `0 9 * * *`）、`every-5min-cleanup`（cron `*/5 * * * *`）
- Cron 解析：5 字段 `m h dom mon dow`，支持 `*` / `整数` / `*/n` / `a-b` / `a,b`，不支持别名
- Dockerfile 会把 `/app` 初始化为 `main` 分支 Git 仓库，并创建一个初始提交

## 手动验证命令

```bash
docker build -t task-scheduler-py .
docker run --rm -d -p 8793:8793 --name task-scheduler-qc task-scheduler-py
curl http://127.0.0.1:8793/health
curl http://127.0.0.1:8793/jobs
curl -X POST http://127.0.0.1:8793/jobs \
  -H 'content-type: application/json' \
  -d '{"name":"qc-job","cron":"*/5 * * * *","command":"echo qc"}'
# 用上一步返回的 job.id 替换 <id>
curl -X POST http://127.0.0.1:8793/jobs/<id>/trigger
curl "http://127.0.0.1:8793/runs?job_id=<id>"
docker stop task-scheduler-qc
docker run --rm task-scheduler-py python -m unittest discover -s tests
docker run --rm task-scheduler-py pwd
docker run --rm task-scheduler-py git status --short
```
