"""Browser upload progress, download isolation, and job cleanup regressions."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import time
import unittest
from unittest.mock import patch

from PIL import Image

import main as web
from detection import detect_watermark_bytes
from testing.legacy_cases import sample_image
from watermark import watermark_bytes
from watermark_progress import WatermarkProgress


class WatermarkProgressTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix="watermark-progress-tests-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        config = patch.dict(web.app.config, TESTING=True, WATERMARK_PROGRESS_ROOT=self.root)
        config.start()
        self.addCleanup(config.stop)
        self.client = web.app.test_client()

    def _submit(self, client, job_id, filename, data):
        return client.post(
            "/insert_submit",
            data={"user-file": (BytesIO(data), filename)},
            headers={"X-Watermark-Job": job_id},
        )

    def _job_url(self, job_id):
        return f"/watermark-progress/{job_id}"

    def _assert_pending(self, job_id):
        url = self._job_url(job_id)
        progress = self.client.get(url)
        self.assertEqual(progress.status_code, 200)
        self.assertTrue(progress.cache_control.no_store)
        self.assertGreater(progress.json["percent"], 0)
        self.assertLess(progress.json["percent"], 100)
        self.assertTrue(progress.json["message"])
        self.assertEqual(self.client.get(url + "/download").status_code, 404)

    def test_overlapping_uploads_and_duplicate_job_id(self):
        first_id, second_id = "a" * 32, "b" * 32
        first_size, second_size = (96, 64), (80, 64)
        uploads = [
            (first_id, "first.png", first_size),
            (second_id, "second.png", second_size),
        ]
        started = {filename: Event() for _, filename, _ in uploads}
        release = {filename: Event() for _, filename, _ in uploads}

        def watermark_during_upload(data, filename, *, progress):
            def report(percent, message):
                progress(percent, message)
                if filename in started and not started[filename].is_set():
                    started[filename].set()
                    if not release[filename].wait(timeout=10):
                        raise AssertionError(f"Timed out waiting to continue {filename}.")

            return watermark_bytes(data, filename, progress=report)

        def submit(job_id, filename, size):
            client = web.app.test_client()
            return self._submit(client, job_id, filename, sample_image(size=size))

        with patch.object(web, "watermark_bytes", side_effect=watermark_during_upload) as processor:
            with ThreadPoolExecutor(max_workers=2) as pool:
                first, second = (pool.submit(submit, *upload) for upload in uploads)
                try:
                    for filename, gate in started.items():
                        self.assertTrue(gate.wait(timeout=5), f"No live progress for {filename}.")
                    self._assert_pending(first_id)
                    self._assert_pending(second_id)

                    duplicate = submit(first_id, "duplicate.png", second_size)
                    self.assertEqual(duplicate.status_code, 409)
                    self.assertTrue(duplicate.cache_control.no_store)
                    self._assert_pending(first_id)

                    release["first.png"].set()
                    first_response = first.result(timeout=5)
                    self.assertEqual(first_response.status_code, 200)
                    self._assert_pending(second_id)

                    duplicate = submit(first_id, "duplicate.png", second_size)
                    self.assertEqual(duplicate.status_code, 409)
                    self.assertEqual(processor.call_count, 2)
                    release["second.png"].set()
                    second_response = second.result(timeout=5)
                finally:
                    for gate in release.values():
                        gate.set()

        for response, (job_id, filename, size) in zip((first_response, second_response), uploads):
            with self.subTest(filename=filename):
                self.assertEqual(response.status_code, 200)
                url = self._job_url(job_id)
                self.assertEqual(self.client.get(url).json["percent"], 100)
                self.assertEqual(response.json["download_url"], url + "/download")
                download = self.client.get(response.json["download_url"], buffered=True)
                self.assertEqual(download.status_code, 200)
                self.assertTrue(download.cache_control.no_store)
                self.assertIn(filename, download.headers["Content-Disposition"])
                self.assertTrue(detect_watermark_bytes(download.data, filename))
                with Image.open(BytesIO(download.data)) as image:
                    self.assertEqual(image.size, size)

    def test_oversized_upload_returns_json_and_discards_job(self):
        job_id = "c" * 32
        data = sample_image()
        with patch.dict(web.app.config, MAX_FILE_SIZE=len(data) - 1):
            with patch.object(web, "watermark_bytes") as processor:
                response = self._submit(self.client, job_id, "large.png", data)
        self.assertEqual(response.status_code, 413)
        self.assertIn("Upload too large", response.json["message"])
        self.assertTrue(response.cache_control.no_store)
        processor.assert_not_called()
        self.assertFalse((self.root / job_id).exists())
        url = self._job_url(job_id)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(url + "/download").status_code, 404)

    def test_expired_progress_is_unavailable_and_pruned_on_new_upload(self):
        expired_id, current_id, next_id = "d" * 32, "e" * 32, "f" * 32
        data = sample_image()
        for job_id in (expired_id, current_id):
            self.assertEqual(self._submit(self.client, job_id, "sample.png", data).status_code, 200)

        expired = WatermarkProgress(self.root, expired_id)
        stale = time() - 7200
        os.utime(expired.history, (stale, stale))
        url = self._job_url(expired_id)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(url + "/download").status_code, 404)

        self.assertEqual(self._submit(self.client, next_id, "sample.png", data).status_code, 200)
        self.assertFalse(expired.directory.exists())
        for job_id in (current_id, next_id):
            current = self.client.get(self._job_url(job_id) + "/download", buffered=True)
            self.assertEqual(current.status_code, 200)
            self.assertTrue(detect_watermark_bytes(current.data, "sample.png"))

    def test_upload_page_loads_progress_enhancement(self):
        page = self.client.get("/system")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'<progress id="watermark-progress-bar"', page.data)
        self.assertIn(b'data-status-url="/watermark-progress/' + b"0" * 32 + b'"', page.data)
        self.assertIn(b'src="/assets/watermark-progress.js"', page.data)
        script = self.client.get("/assets/watermark-progress.js", buffered=True)
        self.assertEqual(script.status_code, 200)
        self.assertIn("javascript", script.mimetype)
