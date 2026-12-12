"""Checks for the browser tester's background runner and persisted status."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch

import tester_runner as runner


class TesterRunnerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        job_root = patch.object(runner, "JOB_ROOT", Path(temp.name))
        job_root.start()
        self.addCleanup(job_root.stop)

    def test_terminal_status_waits_for_open_status_read(self):
        with patch.object(runner.subprocess, "Popen"):
            run_id = runner.start_tester_run("quick")
        directory = runner.JOB_ROOT / run_id
        status_path = directory / "status.json"
        reader_open = Event()
        release_reader = Event()
        writer_attempted_lock = Event()
        replacement_attempted = Event()
        original_lock = runner._file_lock
        original_read = Path.read_text
        original_replace = Path.replace

        @contextmanager
        def observe_lock(path):
            if reader_open.is_set():
                writer_attempted_lock.set()
            with original_lock(path):
                yield

        def hold_status_file(path, *args, **kwargs):
            if path != status_path:
                return original_read(path, *args, **kwargs)
            with path.open(encoding="utf-8") as stream:
                reader_open.set()
                try:
                    self.assertTrue(release_reader.wait(5))
                    return stream.read()
                finally:
                    reader_open.clear()

        def replace_unless_open(path, destination):
            replacement_attempted.set()
            if reader_open.is_set():
                raise PermissionError("The status file is still open for reading")
            return original_replace(path, destination)

        with (patch.object(runner, "_file_lock", observe_lock),
              patch.object(Path, "read_text", hold_status_file),
              patch.object(Path, "replace", replace_unless_open),
              ThreadPoolExecutor(max_workers=2) as executor):
            reader = executor.submit(runner.get_tester_run, run_id)
            try:
                self.assertTrue(reader_open.wait(5))
                writer = executor.submit(runner._write_status, directory, {"status": "passed"})
                self.assertTrue(writer_attempted_lock.wait(5))
                self.assertFalse(replacement_attempted.wait(0.1))
            finally:
                release_reader.set()
            self.assertEqual(reader.result(timeout=5)["status"], "running")
            writer.result(timeout=5)

        self.assertEqual(runner.get_tester_run(run_id)["status"], "passed")

    def test_replacement_failure_keeps_prior_status_and_removes_temporary_file(self):
        with patch.object(runner.subprocess, "Popen"):
            run_id = runner.start_tester_run("quick")
        directory = runner.JOB_ROOT / run_id
        with patch.object(Path, "replace", side_effect=PermissionError("cannot publish")):
            with self.assertRaisesRegex(PermissionError, "cannot publish"):
                runner._write_status(directory, {"status": "passed"})
        self.assertFalse(list(directory.glob("status-*.tmp")))
        self.assertEqual(runner.get_tester_run(run_id)["status"], "running")

    def test_runner_publishes_pass_fail_and_missing_report_results(self):
        examples = ((0, True, "passed"), (1, False, "failed"), (2, None, "error"))
        for exit_code, successful, expected_status in examples:
            with self.subTest(status=expected_status):
                with patch.object(runner.subprocess, "Popen") as launch:
                    run_id = runner.start_tester_run("quick")
                    self.assertEqual(runner.start_tester_run("quick"), run_id)
                    launch.assert_called_once()

                def run_tester(command, **kwargs):
                    self.assertIn("--quick", command)
                    kwargs["stdout"].write(b"Ran the quick checks\n")
                    if successful is not None:
                        report_path = Path(command[command.index("--report") + 1])
                        report_path.write_text(json.dumps({"successful": successful}), encoding="utf-8")
                    return Mock(wait=Mock(return_value=exit_code))

                with patch.object(runner.subprocess, "Popen", side_effect=run_tester):
                    runner._run_job(run_id)

                record = runner.get_tester_run(run_id)
                self.assertEqual(record["status"], expected_status)
                self.assertEqual(record["exit_code"], exit_code)
                self.assertIn("completed_at", record)
                self.assertIn("Ran the quick checks", record["output"])
                self.assertFalse((runner.JOB_ROOT / "active").exists())
                if successful is None:
                    self.assertIsNone(record["report"])
                else:
                    self.assertEqual(record["report"], {"successful": successful})
