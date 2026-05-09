from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from threading import RLock
from typing import Iterable
from uuid import uuid4

from .cron import next_after, parse_cron


JOB_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
JOB_NAME_MAX = 80
COMMAND_MAX = 200


@dataclass(frozen=True)
class Job:
    id: str
    name: str
    cron: str
    command: str
    enabled: bool
    next_run: str
    last_run: str | None
    last_status: str | None
    created_at: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Run:
    id: str
    job_id: str
    started_at: str
    finished_at: str
    status: str
    duration_ms: int
    output: str

    def to_dict(self) -> dict:
        return asdict(self)


class JobStore:
    def __init__(self, initial_jobs: Iterable[dict] | None = None):
        self._jobs: dict[str, Job] = {}
        self._runs: list[Run] = []
        self._lock = RLock()
        for payload in initial_jobs or []:
            self.create(payload)

    def create(self, payload: dict) -> Job:
        job = normalize_job(payload)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def list_jobs(self) -> list[Job]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.created_at)

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def trigger(self, job_id: str) -> Run:
        now = datetime.now(timezone.utc)
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError("job not found")
            run = Run(
                id=str(uuid4()),
                job_id=job.id,
                started_at=_to_iso(now),
                finished_at=_to_iso(now),
                status="success",
                duration_ms=50,
                output=f"executed: {job.command}",
            )
            self._runs.append(run)
            updated = Job(
                id=job.id,
                name=job.name,
                cron=job.cron,
                command=job.command,
                enabled=job.enabled,
                next_run=_to_iso(next_after(now, parse_cron(job.cron))),
                last_run=_to_iso(now),
                last_status="success",
                created_at=job.created_at,
            )
            self._jobs[job.id] = updated
            return run

    def list_runs(self, job_id: str | None = None) -> list[Run]:
        with self._lock:
            runs = list(self._runs)
        if job_id:
            runs = [r for r in runs if r.job_id == job_id]
        runs.sort(key=lambda r: r.started_at, reverse=True)
        return runs


def normalize_job(payload: dict) -> Job:
    if not isinstance(payload, dict):
        raise ValueError("job body must be an object")
    name = str(payload.get("name", "")).strip()
    if not name:
        raise ValueError("name is required")
    if len(name) > JOB_NAME_MAX:
        raise ValueError(f"name must be at most {JOB_NAME_MAX} chars")
    if not JOB_NAME_RE.match(name):
        raise ValueError("name must match [A-Za-z0-9][A-Za-z0-9_-]{0,79}")
    cron_expr = str(payload.get("cron", "")).strip()
    if not cron_expr:
        raise ValueError("cron is required")
    parsed = parse_cron(cron_expr)
    command = str(payload.get("command", "")).strip()
    if not command:
        raise ValueError("command is required")
    if len(command) > COMMAND_MAX:
        raise ValueError(f"command must be at most {COMMAND_MAX} chars")
    enabled_raw = payload.get("enabled", True)
    if not isinstance(enabled_raw, bool):
        raise ValueError("enabled must be a boolean")
    now_dt = datetime.now(timezone.utc)
    return Job(
        id=str(uuid4()),
        name=name,
        cron=cron_expr,
        command=command,
        enabled=enabled_raw,
        next_run=_to_iso(next_after(now_dt, parsed)),
        last_run=None,
        last_status=None,
        created_at=_to_iso(now_dt),
    )


def _to_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")


def create_default_store() -> JobStore:
    return JobStore(
        [
            {
                "name": "daily-report",
                "cron": "0 9 * * *",
                "command": "echo daily-report",
            },
            {
                "name": "every-5min-cleanup",
                "cron": "*/5 * * * *",
                "command": "echo cleanup",
            },
        ]
    )
