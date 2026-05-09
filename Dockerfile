FROM python:3.12

# 任务调度器服务只使用 Python 标准库，源码、测试和项目元数据都在 /app 中运行。
# 关闭字节码写入，避免 unittest 跑过之后初始仓库里出现 __pycache__/ 缓存。
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# 复制 cron 解析、Job/Run 模型、HTTP 路由、测试与说明文档，形成可直接审阅的初始代码现场。
COPY . /app/

# 构建镜像时先跑 cron 解析、Job 存储和 HTTP 路由测试，再把通过验证的代码固化为干净 Git 仓库。
RUN python -m unittest discover -s tests \
    && git init -b main \
    && git config user.email "agent@example.invalid" \
    && git config user.name "Agent Fixture" \
    && git add . \
    && git commit -m "Initial task scheduler fixture"

EXPOSE 8793

# 默认启动任务调度 HTTP 服务，质检可通过 /health、/jobs 和 /runs 验证运行状态。
CMD ["python", "-m", "task_scheduler.server"]
