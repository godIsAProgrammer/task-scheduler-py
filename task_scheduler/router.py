from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

from .cron import CronUnreachable, InvalidCron
from .store import JobStore, create_default_store


class TaskSchedulerRouter:
    def __init__(self, store: JobStore | None = None):
        self.store = store or create_default_store()

    def handle(self, handler) -> None:
        parsed = urlparse(handler.path)
        method = handler.command

        if method == "GET" and parsed.path == "/health":
            return send_json(handler, 200, {"ok": True})

        if method == "GET" and parsed.path == "/jobs":
            jobs = [j.to_dict() for j in self.store.list_jobs()]
            return send_json(handler, 200, {"jobs": jobs})

        if method == "POST" and parsed.path == "/jobs":
            try:
                job = self.store.create(read_json(handler))
            except (InvalidCron, CronUnreachable, ValueError) as error:
                return send_json(handler, 400, {"error": str(error)})
            return send_json(handler, 201, {"job": job.to_dict()})

        if method == "GET" and parsed.path == "/runs":
            params = parse_qs(parsed.query)
            job_id_q = first(params, "job_id")
            runs = [r.to_dict() for r in self.store.list_runs(job_id=job_id_q)]
            return send_json(handler, 200, {"runs": runs})

        trigger_id = match_trigger_path(parsed.path)
        if method == "POST" and trigger_id:
            try:
                run = self.store.trigger(trigger_id)
            except KeyError:
                return send_json(handler, 404, {"error": "job not found"})
            except (InvalidCron, CronUnreachable, ValueError) as error:
                return send_json(handler, 400, {"error": str(error)})
            return send_json(handler, 200, {"run": run.to_dict()})

        job_id = match_job_path(parsed.path)
        if method == "GET" and job_id:
            job = self.store.get(job_id)
            if job is None:
                return send_json(handler, 404, {"error": "job not found"})
            return send_json(handler, 200, {"job": job.to_dict()})

        return send_json(handler, 404, {"error": "not found"})


def first(params: dict, key: str) -> str | None:
    values = params.get(key)
    return values[0] if values else None


def match_job_path(path: str) -> str | None:
    prefix = "/jobs/"
    if not path.startswith(prefix):
        return None
    rest = path[len(prefix) :]
    if "/" in rest:
        return None
    return rest or None


def match_trigger_path(path: str) -> str | None:
    prefix = "/jobs/"
    suffix = "/trigger"
    if path.startswith(prefix) and path.endswith(suffix):
        job_id = path[len(prefix) : -len(suffix)]
        return job_id or None
    return None


def read_json(handler) -> dict:
    length = int(handler.headers.get("content-length", "0") or "0")
    if length > 100_000:
        raise ValueError("request body is too large")
    raw = handler.rfile.read(length).decode("utf-8") if length else "{}"
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("invalid json") from exc
    if not isinstance(payload, dict):
        raise ValueError("json body must be an object")
    return payload


def send_json(handler, status: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    handler.send_response(status)
    handler.send_header("content-type", "application/json; charset=utf-8")
    handler.send_header("content-length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)
