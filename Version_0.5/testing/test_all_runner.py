"""Checks for selection, isolation, and reporting in the combined suite."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


class AllRunnerTests(unittest.TestCase):
    def test_all_combines_discovery_and_regressions_without_duplicates(self):
        import tester

        duplicate = tester.ImageTests("test_supported_image_formats")
        extra = unittest.FunctionTestCase(lambda: None, description="discovered fixture")
        discovered = unittest.TestSuite((unittest.TestSuite((duplicate, extra)),))
        with patch.object(unittest.TestLoader, "discover", return_value=discovered) as discover:
            counts = [test.id() for test in tester._test_cases(tester.build_suite("all"))]
        self.assertEqual(counts.count(duplicate.id()), 1)
        self.assertEqual(counts.count(extra.id()), 1)
        self.assertIn(tester.MediaTests("test_stock_video_roundtrips").id(), counts)
        discover.assert_called_once()

    def test_report_records_skips_and_uses_temporary_service_databases(self):
        import tester

        original = {"SYSTEM_STATE_DB": "deployment-system.sqlite3",
                    "TESTER_STATE_DB": "deployment-tester.sqlite3"}
        isolated = []

        def build(mode):
            self.assertEqual(mode, "all")
            for key, value in original.items():
                path = Path(os.environ[key])
                self.assertNotEqual(str(path), value)
                self.assertTrue(path.parent.is_dir())
                isolated.append(path)
            return unittest.TestSuite((
                unittest.FunctionTestCase(lambda: self.skipTest("Optional stress fixture")),
            ))

        with TemporaryDirectory() as directory, patch.dict(os.environ, original):
            report_path = Path(directory) / "report.json"
            with patch.object(tester, "build_suite", side_effect=build):
                self.assertEqual(tester.run_tests(report_path=report_path, all_tests=True), 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual({key: os.environ[key] for key in original}, original)

        self.assertEqual(len(isolated), 2)
        self.assertTrue(all(not path.parent.exists() for path in isolated))
        self.assertEqual(report["mode"], "all")
        self.assertTrue(report["successful"])
        self.assertEqual(report["tests_run"], 1)
        self.assertEqual(report["selected_tests"], [report["skip_details"][0]["test"]])
        self.assertEqual(report["skip_details"][0]["reason"], "Optional stress fixture")
