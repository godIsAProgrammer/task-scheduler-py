import unittest

from task_scheduler.cron import InvalidCron
from task_scheduler.store import JobStore, create_default_store, normalize_job


class NormalizeJobTest(unittest.TestCase):
    def test_creates_job_with_next_run(self):
        job = normalize_job({"name": "demo", "cron": "*/5 * * * *", "command": "echo hi"})
        self.assertEqual(job.name, "demo")
        self.assertEqual(job.cron, "*/5 * * * *")
        self.assertEqual(job.command, "echo hi")
        self.assertTrue(job.enabled)
        self.assertTrue(job.next_run.endswith("Z"))
        self.assertIsNone(job.last_run)
        self.assertIsNone(job.last_status)

    def test_rejects_missing_name(self):
        with self.assertRaisesRegex(ValueError, "name"):
            normalize_job({"name": "", "cron": "* * * * *", "command": "echo"})

    def test_rejects_invalid_cron(self):
        with self.assertRaises(InvalidCron):
            normalize_job({"name": "n1", "cron": "* * *", "command": "echo"})

    def test_rejects_missing_command(self):
        with self.assertRaisesRegex(ValueError, "command"):
            normalize_job({"name": "n1", "cron": "* * * * *", "command": ""})

    def test_rejects_non_bool_enabled(self):
        with self.assertRaisesRegex(ValueError, "enabled"):
            normalize_job({"name": "n1", "cron": "* * * * *", "command": "x", "enabled": 1})


class JobStoreTest(unittest.TestCase):
    def test_default_store_has_two_jobs(self):
        store = create_default_store()
        names = [j.name for j in store.list_jobs()]
        self.assertIn("daily-report", names)
        self.assertIn("every-5min-cleanup", names)
        self.assertEqual(len(names), 2)

    def test_create_and_get(self):
        store = JobStore()
        job = store.create({"name": "n1", "cron": "* * * * *", "command": "echo n1"})
        self.assertIs(store.get(job.id), job)

    def test_get_missing_returns_none(self):
        store = JobStore()
        self.assertIsNone(store.get("does-not-exist"))

    def test_trigger_records_run_and_updates_last(self):
        store = JobStore()
        job = store.create({"name": "n1", "cron": "*/5 * * * *", "command": "echo n1"})
        run = store.trigger(job.id)
        self.assertEqual(run.job_id, job.id)
        self.assertEqual(run.status, "success")
        self.assertEqual(run.duration_ms, 50)
        updated = store.get(job.id)
        self.assertEqual(updated.last_status, "success")
        self.assertIsNotNone(updated.last_run)

    def test_trigger_missing_raises_key_error(self):
        store = JobStore()
        with self.assertRaises(KeyError):
            store.trigger("missing-id")

    def test_list_runs_filters_by_job(self):
        store = JobStore()
        job_a = store.create({"name": "a", "cron": "* * * * *", "command": "echo a"})
        job_b = store.create({"name": "b", "cron": "* * * * *", "command": "echo b"})
        store.trigger(job_a.id)
        store.trigger(job_b.id)
        store.trigger(job_a.id)
        a_runs = store.list_runs(job_id=job_a.id)
        self.assertEqual(len(a_runs), 2)
        self.assertTrue(all(r.job_id == job_a.id for r in a_runs))

    def test_list_runs_sorted_started_at_desc(self):
        store = JobStore()
        job = store.create({"name": "n1", "cron": "* * * * *", "command": "echo"})
        store.trigger(job.id)
        store.trigger(job.id)
        runs = store.list_runs()
        self.assertGreaterEqual(runs[0].started_at, runs[-1].started_at)


if __name__ == "__main__":
    unittest.main()
