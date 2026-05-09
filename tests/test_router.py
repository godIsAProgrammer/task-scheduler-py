import io
import json
import unittest

from task_scheduler.router import TaskSchedulerRouter
from task_scheduler.store import JobStore


class FakeHandler:
    def __init__(self, method, path, body=None):
        self.command = method
        self.path = path
        raw = json.dumps(body).encode("utf-8") if body is not None else b""
        self.headers = {"content-length": str(len(raw))}
        self.rfile = io.BytesIO(raw)
        self.wfile = io.BytesIO()
        self.status = None
        self.response_headers = []

    def send_response(self, status):
        self.status = status

    def send_header(self, key, value):
        self.response_headers.append((key, value))

    def end_headers(self):
        pass

    @property
    def json_body(self):
        return json.loads(self.wfile.getvalue().decode("utf-8"))


class RouterTest(unittest.TestCase):
    def route(self, method, path, body=None, store=None):
        handler = FakeHandler(method, path, body)
        TaskSchedulerRouter(store or JobStore()).handle(handler)
        return handler

    def test_health_endpoint(self):
        response = self.route("GET", "/health")
        self.assertEqual(response.status, 200)
        self.assertEqual(response.json_body, {"ok": True})

    def test_create_job(self):
        response = self.route(
            "POST",
            "/jobs",
            {"name": "qc", "cron": "*/5 * * * *", "command": "echo qc"},
        )
        self.assertEqual(response.status, 201)
        self.assertEqual(response.json_body["job"]["name"], "qc")
        self.assertTrue(response.json_body["job"]["next_run"].endswith("Z"))

    def test_create_job_invalid_cron_returns_400(self):
        response = self.route(
            "POST", "/jobs", {"name": "qc", "cron": "* *", "command": "echo"}
        )
        self.assertEqual(response.status, 400)
        self.assertIn("5 fields", response.json_body["error"])

    def test_create_job_missing_command_returns_400(self):
        response = self.route(
            "POST", "/jobs", {"name": "qc", "cron": "* * * * *", "command": ""}
        )
        self.assertEqual(response.status, 400)

    def test_list_jobs(self):
        store = JobStore()
        store.create({"name": "j1", "cron": "* * * * *", "command": "echo"})
        store.create({"name": "j2", "cron": "* * * * *", "command": "echo"})
        response = self.route("GET", "/jobs", store=store)
        self.assertEqual(response.status, 200)
        names = [j["name"] for j in response.json_body["jobs"]]
        self.assertEqual(set(names), {"j1", "j2"})

    def test_get_single_job(self):
        store = JobStore()
        job = store.create({"name": "n1", "cron": "* * * * *", "command": "echo"})
        response = self.route("GET", f"/jobs/{job.id}", store=store)
        self.assertEqual(response.status, 200)
        self.assertEqual(response.json_body["job"]["id"], job.id)

    def test_get_missing_job_returns_404(self):
        response = self.route("GET", "/jobs/no-such-id")
        self.assertEqual(response.status, 404)

    def test_trigger_writes_run(self):
        store = JobStore()
        job = store.create({"name": "n1", "cron": "*/5 * * * *", "command": "echo"})
        response = self.route("POST", f"/jobs/{job.id}/trigger", body={}, store=store)
        self.assertEqual(response.status, 200)
        self.assertEqual(response.json_body["run"]["job_id"], job.id)
        self.assertEqual(response.json_body["run"]["status"], "success")

    def test_trigger_missing_job_returns_404(self):
        response = self.route("POST", "/jobs/no-such-id/trigger", body={})
        self.assertEqual(response.status, 404)

    def test_runs_filtered_by_job_id(self):
        store = JobStore()
        a = store.create({"name": "a", "cron": "* * * * *", "command": "echo a"})
        b = store.create({"name": "b", "cron": "* * * * *", "command": "echo b"})
        store.trigger(a.id)
        store.trigger(b.id)
        response = self.route("GET", f"/runs?job_id={a.id}", store=store)
        self.assertEqual(response.status, 200)
        runs = response.json_body["runs"]
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["job_id"], a.id)

    def test_unknown_path_returns_404(self):
        response = self.route("GET", "/whatever")
        self.assertEqual(response.status, 404)

    def test_invalid_json_body_returns_400(self):
        handler = FakeHandler("POST", "/jobs", body=[1, 2, 3])
        TaskSchedulerRouter(JobStore()).handle(handler)
        self.assertEqual(handler.status, 400)
        self.assertIn("object", handler.json_body["error"])


if __name__ == "__main__":
    unittest.main()
