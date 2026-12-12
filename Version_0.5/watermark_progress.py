"""Temporary, per-upload browser progress shared by workers on one server."""

import json
from pathlib import Path
import re
import shutil
import time


_LIFETIME = 3600
_JOB_ID = re.compile(r"[0-9a-f]{32}")


class WatermarkProgress:
    def __init__(self, root: Path, job_id: str):
        if not _JOB_ID.fullmatch(job_id):
            raise ValueError("Invalid watermark job ID.")
        self.directory = root / job_id
        self.history = self.directory / "progress.jsonl"
        self.result = self.directory / "result"

    def start(self):
        root = self.directory.parent
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        cutoff = time.time() - _LIFETIME
        for directory in root.iterdir():
            if not _JOB_ID.fullmatch(directory.name) or not directory.is_dir():
                continue
            try:
                history = directory / self.history.name
                updated = (history if history.exists() else directory).stat().st_mtime
                if updated < cutoff:
                    shutil.rmtree(directory, ignore_errors=True)
            except FileNotFoundError:
                continue
        self.directory.mkdir(mode=0o700)
        try:
            self.report(0, "Preparing your file")
        except OSError:
            self.discard()
            raise

    def _append(self, record):
        # A single request writes each job. Readers ignore an unfinished line.
        line = json.dumps(record, ensure_ascii=True).encode("ascii") + b"\n"
        with self.history.open("ab") as history:
            history.write(line)

    def report(self, percent, message):
        self._append({"percent": percent, "message": message})

    def status(self):
        with self.history.open("rb") as history:
            if self.history.stat().st_mtime < time.time() - _LIFETIME:
                raise FileNotFoundError(self.history)
            content = history.read()
        end = content.rfind(b"\n")
        if end < 0:
            raise FileNotFoundError(self.history)
        return json.loads(content[:end].rsplit(b"\n", 1)[-1])

    def finish(self, marked, filename):
        self.result.write_bytes(marked)
        self._append({"percent": 100, "message": "Watermark applied", "filename": filename})

    def discard(self):
        shutil.rmtree(self.directory, ignore_errors=True)
