"""Run the tester against the system API on separate virtual HTTP origins."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from system_service.api import create_app as create_system
from tester_service.api import create_app as create_tester
from tester_service.cases import CASES
from testing.http_server import http_test_environment
from testing.run_http_suite import print_results


class ServicePairTests(unittest.TestCase):
    def test_setup_run_and_retrieve_across_two_origins(self):
        with TemporaryDirectory() as directory, http_test_environment() as environment:
            root = Path(directory)
            with environment.serve(create_system(root / "system.sqlite3")) as target:
                tester = create_tester(root / "tester.sqlite3", approved_targets=[target], own_targets=[])
                with (environment.serve(tester) as tester_url,
                      environment.client(base_url=tester_url) as client):
                    setup = client.post("/test/setup", json={"target_url": target})
                    self.assertEqual(setup.status_code, 201, setup.text)
                    session = setup.json()
                    self.assertEqual(client.get("/test/report", params=session).status_code, 409)
                    run = client.post("/test/run", json=session)
                    self.assertEqual(run.status_code, 200, run.text)
                    report = run.json()
                    self.assertEqual(report["target_url"], target)
                    self.assertEqual(report["session_id"], session["session_id"])
                    self.assertEqual([r["test_id"] for r in report["results"]], [name for name, _ in CASES])
                    self.assertEqual([r["outcome"] for r in report["results"][:11]], ["pass"] * 11)
                    self.check_persistence_report(report["results"][11])
                    self.assertEqual(set(report["coverage"]), {"code", "component", "system"})
                    self.assertEqual(client.get("/test/report", params=session).json(), report)

    def check_persistence_report(self, diagnostic):
        self.assertEqual(diagnostic["test_id"], "watermark-persistence")
        self.assertIn("Diagnostic only", diagnostic["message"])
        rows = {line.split()[0]: line for line in diagnostic["message"].splitlines()
                if line.startswith(("WP-", "SRC-", "P-", "J-"))}
        self.assertEqual([key for key in rows if key.startswith("WP-")],
                         [f"WP-{i:02}" for i in range(1, 10)])
        for key in ("WP-01", "WP-02", "SRC-J", "WP-09"):
            self.assertIn("PASS", rows[key])
        for src in ("P", "J"):
            for index in (1, 2, 4):
                self.assertRegex(rows[f"{src}-R{index}"], r"PASS .*True +[0-9.]+ +exact")
            self.assertRegex(rows[f"{src}-R3"], r"PASS .*rejected HTTP (400|415)")

        # An improved encoder may recover some or all conversions. A missing or
        # different payload must always fail its row and the diagnostic itself.
        conversions = [key for key in rows if "-C" in key or key in
                       ("WP-03", "WP-04", "WP-05", "WP-06", "WP-07", "WP-08")]
        self.assertEqual(len(conversions), 15)
        for key in conversions:
            retained = " True " in rows[key] and " exact " in rows[key]
            self.assertEqual(rows[key].split()[1], "PASS" if retained else "FAIL", rows[key])
        failed = any(" FAIL " in row for row in rows.values())
        self.assertEqual(diagnostic["outcome"], "fail" if failed else "pass")

    def test_diagnostic_failure_is_visible_and_only_gates_strict_mode(self):
        results = [{"test_id": "health", "outcome": "pass", "message": "Ready."},
                   {"test_id": "watermark-persistence", "outcome": "fail", "message": "Watermark lost."}]
        with redirect_stdout(StringIO()) as output:
            self.assertTrue(print_results(results))
            self.assertFalse(print_results(results, strict=True))
        self.assertRegex(output.getvalue(), r"watermark-persistence\* +FAIL")
