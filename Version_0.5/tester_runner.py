"""Run tester.py in an isolated background process for the website.

Temporary job records are shared by workers on one server instance. The
supervisor owns the timeout and completion record, independently of Flask.
"""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time
from uuid import uuid4
import hashlib


PROJECT_ROOT = Path(__file__).resolve().parent
RUN_TIMEOUT = 180
ALL_RUN_TIMEOUT = 600
FINAL_STATUS_GRACE = 30
_ROOT_ID = hashlib.sha256(str(PROJECT_ROOT).encode()).hexdigest()[:12]
JOB_ROOT = Path(tempfile.gettempdir()) / ("ece30861-tester-" + _ROOT_ID)


class TesterBusyError(RuntimeError):
    """Another tester request owns the worker in a different mode."""


def _run_timeout(mode):
    return ALL_RUN_TIMEOUT if mode == "all" else RUN_TIMEOUT


@contextmanager
def _file_lock(path):
    with path.open("a+b") as guard:
        if guard.seek(0, os.SEEK_END) == 0:
            guard.write(b"\0")
            guard.flush()
        guard.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(guard.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(guard.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            guard.seek(0)
            if os.name == "nt":
                msvcrt.locking(guard.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(guard.fileno(), fcntl.LOCK_UN)


def _instance_lock():
    """Serialize job ownership changes across workers on this instance."""
    JOB_ROOT.mkdir(parents=True, exist_ok=True)
    return _file_lock(JOB_ROOT / "guard")


def _job_directory(run_id):
    if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("Invalid tester run ID.")
    return JOB_ROOT / run_id


def _read_status(directory):
    with _file_lock(directory / "status.lock"):
        content = (directory / "status.json").read_text(encoding="utf-8")
    return json.loads(content)


def _write_status(directory, record):
    temporary = directory / ("status-" + uuid4().hex + ".tmp")
    try:
        temporary.write_text(json.dumps(record, indent=2), encoding="utf-8")
        # Windows refuses replacement while a reader has the destination open.
        with _file_lock(directory / "status.lock"):
            temporary.replace(directory / "status.json")
    finally:
        temporary.unlink(missing_ok=True)


def _release_active_unlocked(run_id):
    lock = JOB_ROOT / "active"
    try:
        if lock.read_text(encoding="ascii").strip() == run_id:
            lock.unlink()
    except FileNotFoundError:
        pass


def _release_lock(run_id):
    with _instance_lock():
        _release_active_unlocked(run_id)


def get_tester_run(run_id):
    """Read a job summary and the tail of its test output."""
    directory = _job_directory(run_id)
    record = _read_status(directory)
    if (record["status"] == "running"
            and time.time() - record["started_at"] > _run_timeout(record["mode"]) + FINAL_STATUS_GRACE):
        record.update(status="error", message="The tester was interrupted or exceeded its time limit. Run it again.")
    try:
        with (directory / "output.log").open("rb") as log:
            log.seek(0, os.SEEK_END)
            log.seek(max(0, log.tell() - 32000))
            record["output"] = log.read().decode("utf-8", errors="replace")
    except FileNotFoundError:
        record["output"] = ""
    return record


def _process_options():
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def start_tester_run(mode="full"):
    """Start a run, or join the current instance's matching run."""
    if mode not in {"full", "quick", "all"}:
        raise ValueError("Choose full, quick, or all tester mode.")
    run_id = uuid4().hex
    lock = JOB_ROOT / "active"
    with _instance_lock():
        for _ in range(3):
            try:
                descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                try:
                    active = lock.read_text(encoding="ascii").strip()
                    current = get_tester_run(active)
                    if current["status"] == "running":
                        if current["mode"] != mode:
                            raise TesterBusyError("A different tester suite is already running.")
                        return active
                    _release_active_unlocked(active)
                except (FileNotFoundError, ValueError):
                    # The supervisor may have been interrupted before setup.
                    if lock.exists() and time.time() - lock.stat().st_mtime < 30:
                        raise RuntimeError("Another tester run is starting. Try again shortly.")
                    lock.unlink(missing_ok=True)
            else:
                with os.fdopen(descriptor, "w", encoding="ascii") as owner:
                    owner.write(run_id)
                break
        else:
            raise TesterBusyError("The tester is busy. Try again shortly.")

        # Publish the status before another request can inspect the owner.
        directory = _job_directory(run_id)
        try:
            directory.mkdir()
            _write_status(directory, {
                "id": run_id, "mode": mode, "status": "running",
                "message": "The automatic tester is running.",
                "started_at": time.time(), "report": None,
            })
            subprocess.Popen(
                [sys.executable, "-B", str(Path(__file__).resolve()), "--job", run_id],
                cwd=str(PROJECT_ROOT), stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                **_process_options(),
            )
        except Exception:
            _release_active_unlocked(run_id)
            raise
    return run_id


def _stop_test_process(process):
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=10, check=False,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=10)


def _run_job(run_id):
    directory = _job_directory(run_id)
    record = _read_status(directory)
    command = [sys.executable, "-B", str(PROJECT_ROOT / "tester.py"),
               "--report", str(directory / "report.json")]
    mode = record["mode"]
    timeout = _run_timeout(mode)
    if mode == "quick":
        command.append("--quick")
    elif mode == "all":
        command.append("--all")
    try:
        with (directory / "output.log").open("wb") as log:
            process = subprocess.Popen(
                command, cwd=str(PROJECT_ROOT), stdin=subprocess.DEVNULL,
                stdout=log, stderr=subprocess.STDOUT, **_process_options(),
            )
            try:
                exit_code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _stop_test_process(process)
                record.update(status="error", message=f"The tester exceeded the {timeout}-second time limit.")
                return
        record["exit_code"] = exit_code
        report_path = directory / "report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        record["report"] = report
        successful = exit_code == 0 and report["successful"]
        record.update(
            status="passed" if successful else "failed",
            message="All automatic checks passed." if successful else "Some automatic checks failed. Review the test output.",
        )
    except Exception:
        record.update(status="error", message="The tester could not finish. See the test output for details.")
    finally:
        record["completed_at"] = time.time()
        try:
            _write_status(directory, record)
        finally:
            _release_lock(run_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", required=True, help=argparse.SUPPRESS)
    _run_job(parser.parse_args().job)
