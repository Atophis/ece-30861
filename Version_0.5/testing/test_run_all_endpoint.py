"""In-process checks for the single-request HTTP tester and its worker."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import Mock, patch

import main as website
import tester_runner as runner


class RunAllEndpointTests(unittest.TestCase):
    url = "https://aimark.test/tester/run-all"
    run_id = "f" * 32

    def isolated_job_root(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        job_root = Path(folder.name)
        replace_root = patch.object(runner, "JOB_ROOT", job_root)
        replace_root.start()
        self.addCleanup(replace_root.stop)
        return job_root

    def test_whitespace_heartbeats_precede_single_terminal_report(self):
        running = {"id": self.run_id, "mode": "all", "status": "running"}
        passed = {**running, "status": "passed", "message": "Passed.",
                  "report": {"successful": True, "tests_run": 2}}
        client = website.app.test_client()
        with (patch.object(website, "start_tester_run", return_value=self.run_id) as start,
              patch.object(website, "get_tester_run", side_effect=[running, passed]) as retrieve,
              patch.object(website.time, "sleep") as sleep):
            response = client.post(self.url, buffered=False)
            self.addCleanup(response.close)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "application/json")
            self.assertEqual(response.headers["X-Accel-Buffering"], "no")
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertIn("no-transform", response.headers["Cache-Control"])
            chunks = iter(response.response)
            self.assertEqual(next(chunks), b"\n")
            retrieve.assert_not_called()
            self.assertEqual(next(chunks), b"\n")
            self.assertEqual(json.loads(b"".join(chunks)), passed)
        start.assert_called_once_with("all")
        self.assertEqual(retrieve.call_count, 2)
        sleep.assert_called_once()

    def test_request_has_no_mode_target_or_other_options(self):
        client = website.app.test_client()
        with patch.object(website, "start_tester_run") as start:
            self.assertEqual(client.get(self.url).status_code, 405)
            self.assertEqual(client.post(self.url + "?target=https://other.test").status_code, 400)
            response = client.post(self.url, json={"mode": "quick"})
            self.assertEqual(response.status_code, 400)
            self.assertIn("message", response.get_json())
        start.assert_not_called()

    def test_overlapping_requests_share_one_run_and_conflicting_mode_gets_409(self):
        root = self.isolated_job_root()
        callers = Barrier(2)

        def request_run():
            callers.wait(timeout=5)
            return website.app.test_client().post(self.url, buffered=False)

        with patch.object(runner.subprocess, "Popen") as launch:
            with ThreadPoolExecutor(max_workers=2) as pool:
                responses = [pool.submit(request_run) for _ in range(2)]
                responses = [future.result(timeout=10) for future in responses]
            for response in responses:
                self.addCleanup(response.close)
                self.assertEqual(response.status_code, 200)
            launch.assert_called_once()
            active = (root / "active").read_text(encoding="ascii")
            record = runner.get_tester_run(active)
            self.assertEqual(record["mode"], "all")
            rejected = website.app.test_client().post(
                "https://aimark.test/tester/run", data={"mode": "quick"},
            )
            self.assertEqual(rejected.status_code, 409)
            record.update(status="passed", report={"successful": True})
            runner._write_status(root / active, record)
            for response in responses:
                self.assertEqual(response.get_json()["id"], active)
                self.assertEqual(response.get_json()["status"], "passed")

        with patch.object(runner.subprocess, "Popen"):
            runner.start_tester_run("quick")
        rejected = website.app.test_client().post(self.url)
        self.assertEqual(rejected.status_code, 409)
        self.assertIn("message", rejected.get_json())

    def test_started_request_returns_an_error_record_if_status_is_unavailable(self):
        client = website.app.test_client()
        with (patch.object(website, "start_tester_run", return_value=self.run_id),
              patch.object(website, "get_tester_run", side_effect=OSError("internal path")),
              patch.object(website.app.logger, "exception")):
            response = client.post(self.url)
            self.assertEqual(response.status_code, 200)
            result = response.get_json()
        self.assertEqual(result["id"], self.run_id)
        self.assertEqual(result["mode"], "all")
        self.assertEqual(result["status"], "error")
        self.assertIsNone(result["report"])
        self.assertNotIn("internal path", result["message"])

    def test_all_worker_mode_selects_all_suites_and_uses_its_longer_timeout(self):
        root = self.isolated_job_root()
        report = {"successful": True, "tests_run": 2}
        process = Mock(wait=Mock(return_value=0))

        def run_tests(command, **_options):
            self.assertIn("--all", command)
            self.assertNotIn("--quick", command)
            report_path = Path(command[command.index("--report") + 1])
            report_path.write_text(json.dumps(report), encoding="utf-8")
            return process

        with patch.object(runner.subprocess, "Popen"):
            run_id = runner.start_tester_run("all")
        with patch.object(runner.subprocess, "Popen", side_effect=run_tests):
            runner._run_job(run_id)
        process.wait.assert_called_once_with(timeout=runner.ALL_RUN_TIMEOUT)
        self.assertEqual(runner.get_tester_run(run_id)["report"], report)
        self.assertEqual(runner.get_tester_run(run_id)["status"], "passed")
        self.assertFalse((root / "active").exists())
