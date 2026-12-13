"""Run the service's automated checks: python tester.py [--quick | --all] [--report PATH].

The full suite covers synthetic and stock media, local Flask workflows, upload
progress, and the website tester. --quick omits audio/video checks. All checks
run locally. --all adds the discoverable unit, integration, and contract tests.
"""

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

try:
    from testing.legacy_cases import (
        PROJECT_ROOT,
        CommandLineTests,
        ConfigurationTests,
        ImageTests,
        MediaTests,
        WebTests,
    )
    from testing.test_fibpixels_watermark import FibPixelsTests
    from testing.test_tester_runner import TesterRunnerTests
    from testing.test_watermark_progress import WatermarkProgressTests
    from testing.test_wavelet_watermark import WaveletTests
except ImportError as exc:
    print(f"Cannot load the application: {exc}", file=sys.stderr)
    print("Install requirements.txt with the Python interpreter running this tester.", file=sys.stderr)
    raise SystemExit(2)


def _test_cases(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from _test_cases(test)
        else:
            yield test


def build_suite(mode):
    classes = [
        ImageTests, WaveletTests, FibPixelsTests, WebTests, WatermarkProgressTests, TesterRunnerTests,
        ConfigurationTests, CommandLineTests,
    ]
    if mode != "quick":
        classes.append(MediaTests)
    loader = unittest.TestLoader()
    regression = unittest.TestSuite(loader.loadTestsFromTestCase(case) for case in classes)
    if mode != "all":
        return regression
    discovered = loader.discover(str(PROJECT_ROOT), top_level_dir=str(PROJECT_ROOT))
    tests = {}
    for test in _test_cases(unittest.TestSuite((regression, discovered))):
        tests.setdefault(test.id(), test)
    return unittest.TestSuite(tests.values())


def run_tests(quick=False, report_path=None, *, all_tests=False):
    """Run checks and return 0 for success, 1 for test failures, or 2 for a report error."""
    if quick and all_tests:
        raise ValueError("Choose either quick or all.")
    mode = "all" if all_tests else "quick" if quick else "full"
    with ExitStack() as stack:
        if all_tests:
            root = Path(stack.enter_context(TemporaryDirectory(prefix="ece30861-all-tests-")))
            # API modules open their default databases during test discovery.
            stack.enter_context(patch.dict(os.environ, {
                "SYSTEM_STATE_DB": str(root / "system.sqlite3"),
                "TESTER_STATE_DB": str(root / "tester.sqlite3"),
            }))
        return _run_suite(mode, report_path)


def _run_suite(mode, report_path):
    print(f"Running {mode} tests against {PROJECT_ROOT}", file=sys.stderr, flush=True)
    print("Tests use temporary state and bundled or generated fixtures.", file=sys.stderr, flush=True)
    started = time.perf_counter()
    suite = build_suite(mode)
    selected_tests = [test.id() for test in _test_cases(suite)]
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    elapsed = time.perf_counter() - started
    if report_path is not None:
        report = {
            "mode": mode,
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "project_directory": str(PROJECT_ROOT),
            "successful": result.wasSuccessful(),
            "tests_run": result.testsRun,
            "failures": len(result.failures),
            "errors": len(result.errors),
            "skipped": len(result.skipped),
            "elapsed_seconds": round(elapsed, 3),
            "failure_details": [
                {"test": test.id(), "traceback": detail}
                for test, detail in result.failures + result.errors
            ],
        }
        if mode == "all":
            report["selected_tests"] = selected_tests
            report["skip_details"] = [
                {"test": test.id(), "reason": reason} for test, reason in result.skipped
            ]
            report["unexpected_successes"] = [test.id() for test in result.unexpectedSuccesses]
        try:
            report_path = Path(report_path)
            report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"Could not write test report: {exc}", file=sys.stderr)
            return 2
        print(f"JSON report: {report_path.resolve()}", file=sys.stderr)
    return 0 if result.wasSuccessful() else 1


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="Run the local suite without audio/video checks")
    mode.add_argument("--all", action="store_true", help="Include all discoverable tests and the local regression suite")
    parser.add_argument("--report", type=Path, metavar="PATH", help="Write a JSON report, replacing PATH if it exists")
    args = parser.parse_args()
    return run_tests(quick=args.quick, report_path=args.report, all_tests=args.all)


if __name__ == "__main__":
    raise SystemExit(_main())
