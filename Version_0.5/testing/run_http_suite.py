"""Run the cross-team HTTP tests and print the saved report for manual review."""

import argparse
from collections import Counter
from contextlib import contextmanager
import os
from pathlib import Path
from shutil import get_terminal_size
from tempfile import TemporaryDirectory
import textwrap
from unittest.mock import patch

import httpx

from tester_service.cases import CASES, DIAGNOSTIC_CASES
from tester_service.client import RUN_SECONDS
from testing.http_server import http_test_environment


@contextmanager
def local_services():
    # Both API modules initialize a default database at import time.
    with (TemporaryDirectory() as directory,
          patch.dict(os.environ, {
              "SYSTEM_STATE_DB": str(Path(directory) / "system.sqlite3"),
              "TESTER_STATE_DB": str(Path(directory) / "tester.sqlite3"),
          }),
          http_test_environment() as environment):
        from system_service.api import create_app as create_system
        from tester_service.api import create_app as create_tester

        with environment.serve(create_system()) as target:
            tester = create_tester(approved_targets=[target], own_targets=[target])
            with environment.serve(tester) as url:
                yield environment, url, target


def run_http_suite(tester, target, *, strict=False, client_factory=httpx.Client):
    with client_factory(base_url=tester, timeout=RUN_SECONDS + 15, trust_env=False) as client:
        setup = client.post("/test/setup", json={"target_url": target})
        setup.raise_for_status()
        session = setup.json()
        print(f"Target  {target}\nSession {session['session_id']}", flush=True)
        run = client.post("/test/run", json=session)
        if run.status_code != 500:  # An aborted run can still have a saved report.
            run.raise_for_status()
        saved = client.get("/test/report", params=session)
        saved.raise_for_status()
        report = saved.json()

    results = report["results"]
    success = print_results(results, strict=strict)
    if [item["test_id"] for item in results] != [name for name, _ in CASES]:
        raise RuntimeError("The returned test list differs from this version. Check the running tester.")
    if run.status_code == 500 or run.json() != report or report["session_id"] != session["session_id"]:
        raise RuntimeError("The run aborted or its saved report did not match this session.")
    if report["target_url"].rstrip("/") != target.rstrip("/"):
        raise RuntimeError("The saved report is for a different target.")
    return success


def print_results(results, *, strict=False):
    """Show every reported outcome and apply the selected exit policy."""
    width = min(120, max(72, get_terminal_size(fallback=(120, 24)).columns))
    details = []
    required = [item for item in results if item["test_id"] not in DIAGNOSTIC_CASES]
    diagnostics = [item for item in results if item["test_id"] in DIAGNOSTIC_CASES]
    print(f"\n{'Test':<22} {'Result':<7} Details")
    print("-" * width)
    for item in results:
        title, _, detail = item["message"].partition("\n")
        status = item["outcome"].upper()
        name = item["test_id"] + ("*" if item["test_id"] in DIAGNOSTIC_CASES else "")
        prefix = f"{name:<22} {status:<7} "
        print(textwrap.fill(title, width=width, initial_indent=prefix, subsequent_indent=" " * len(prefix)))
        if detail:
            details.append(f"\n{item['test_id']}\n{detail}")
    print()
    for label, group in (("Required", required), ("Diagnostic*", diagnostics)):
        counts = Counter(item["outcome"] for item in group)
        print(f"{label:<12} {counts['pass']}/{len(group)} passed, {counts['fail']} failed, "
              f"{counts['error']} errors, {counts['skip']} skipped")
    if diagnostics:
        print("* Strict mode requires diagnostics to pass." if strict else
              "* Diagnostics do not affect the exit code unless you use --strict.")
    for detail in details:
        print(detail)
    return all(item["outcome"] == "pass" for item in (results if strict else required))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tester", help="Existing tester base URL, used with --target")
    parser.add_argument("--target", help="Approved system base URL, used with --tester")
    parser.add_argument("--strict", action="store_true",
                        help="Exit 1 if any test fails, errors or is skipped. By default only required tests count.")
    args = parser.parse_args()
    if bool(args.tester) != bool(args.target):
        parser.error("Supply both URLs or omit both to test temporary in-process services.")
    try:
        if args.tester:
            return int(not run_http_suite(args.tester, args.target, strict=args.strict))
        with local_services() as (environment, tester, target):
            return int(not run_http_suite(tester, target, strict=args.strict, client_factory=environment.client))
    except (httpx.HTTPError, RuntimeError) as exc:
        parser.exit(2, f"HTTP suite error - {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
