"""Local browser, media, and command-line regression cases."""

from fractions import Fraction
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageOps

import detection as detector
import main as web
import watermark as wm


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"


def stock_fixtures(extensions):
    return sorted(
        path for path in FIXTURE_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in extensions
    )


def sample_image(suffix=".png", size=(96, 64), transparent=False):
    mode = "RGBA" if transparent else "RGB"
    color = (45, 70, 90, 32) if transparent else (45, 70, 90)
    image = Image.new(mode, size, color)
    output = BytesIO()
    image.save(output, format="PNG" if suffix == ".png" else "JPEG")
    return output.getvalue()


class ImageTests(unittest.TestCase):
    def test_supported_image_formats(self):
        for suffix in sorted(wm.IMAGE_EXTENSIONS):
            with self.subTest(extension=suffix):
                original = sample_image(suffix)
                self.assertIs(detector.detect_watermark_bytes(original, "sample" + suffix), False)
                marked = wm.watermark_bytes(original, "sample" + suffix)
                self.assertNotEqual(original, marked)
                self.assertIs(detector.detect_watermark_bytes(marked, "sample" + suffix), True)

    def test_stock_image_roundtrips(self):
        fixtures = stock_fixtures(wm.IMAGE_EXTENSIONS)
        self.assertTrue(fixtures, f"No stock images found in {FIXTURE_DIR}")
        for source in fixtures:
            with self.subTest(fixture=source.name):
                original = source.read_bytes()
                self.assertIs(detector.detect_watermark_bytes(original, source.name), False)
                marked = wm.watermark_bytes(original, source.name)
                self.assertNotEqual(marked, original)
                self.assertIs(detector.detect_watermark_bytes(marked, source.name), True)
                with Image.open(BytesIO(original)) as clean, Image.open(BytesIO(marked)) as output:
                    output.load()
                    self.assertEqual(output.format, clean.format)
                    self.assertEqual(output.size, ImageOps.exif_transpose(clean).size)

    def test_small_images_and_transparency(self):
        for size in [(16, 16), (8, 32), (17, 25), (96, 64)]:
            for alpha in (0, 32, 255):
                with self.subTest(size=size, alpha=alpha):
                    source = Image.new("RGBA", size, (45, 70, 90, alpha))
                    original = BytesIO()
                    source.save(original, format="PNG")
                    marked = wm.watermark_bytes(original.getvalue(), "sample.png")
                    self.assertIs(detector.detect_watermark_bytes(marked, "sample.png"), True)
                    with Image.open(BytesIO(marked)) as image:
                        self.assertEqual(image.size, size)
                        np.testing.assert_array_equal(np.array(image)[:, :, 3], np.array(source)[:, :, 3])

    def test_below_wavelet_capacity(self):
        for size in ((8, 8), (14, 18)):
            with self.subTest(size=size):
                original = sample_image(size=size)
                self.assertIs(detector.detect_watermark_bytes(original, "small.png"), False)
                with self.assertRaises(wm.WatermarkError):
                    wm.watermark_bytes(original, "small.png")

    def test_jpeg_encoding_rejects_lost_watermark(self):
        # Recompression survival is not guaranteed. The encoder must reject
        # its own JPEG output if post-save wavelet verification fails.
        with patch.object(wm, "_image_has_wavelet_watermark", return_value=False):
            with self.assertRaisesRegex(wm.WatermarkError, "encoding damaged"):
                wm.watermark_bytes(sample_image(".jpeg"), "sample.jpeg")

    def test_file_api_preserves_original_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory(prefix="watermark-file-test-") as directory:
            source, output = Path(directory) / "original.png", Path(directory) / "marked.png"
            original = sample_image()
            source.write_bytes(original)
            self.assertEqual(wm.watermark_file(source, output), output)
            self.assertEqual(source.read_bytes(), original)
            self.assertIs(detector.detect_watermark_file(source), False)
            self.assertIs(detector.detect_watermark_file(output), True)
            with self.assertRaises(FileExistsError):
                wm.watermark_file(source, output)
            with self.assertRaises(wm.WatermarkError):
                wm.watermark_file(source, source)
            with self.assertRaises(wm.WatermarkError):
                wm.watermark_file(source, Path(directory) / "different.wav")
            with self.assertRaises(OSError):
                detector.detect_watermark_file(Path(directory) / "missing.png")

    def test_invalid_inputs_raise_instead_of_returning_false(self):
        for filename, data in [("empty.png", b""), ("broken.png", b"invalid image"), ("notes.txt", b"text")]:
            with self.subTest(filename=filename):
                with self.assertRaises(wm.WatermarkError):
                    detector.detect_watermark_bytes(data, filename)
                with self.assertRaises(wm.WatermarkError):
                    wm.watermark_bytes(data, filename)


class WebTests(unittest.TestCase):
    def setUp(self):
        original_config = dict(web.app.config)
        original_file, original_name = web.temp_file, web.original_name
        original_logging = web.app.logger.disabled

        def restore():
            web.app.config.clear()
            web.app.config.update(original_config)
            web.temp_file, web.original_name = original_file, original_name
            web.app.logger.disabled = original_logging

        self.addCleanup(restore)
        web.app.config["TESTING"] = True
        web.app.logger.disabled = True
        web.temp_file = None
        web.original_name = None
        self.client = web.app.test_client()

    def upload(self, route, data, filename="sample.png"):
        return self.client.post(route, data={"user-file": (BytesIO(data), filename)})

    def test_navigation_and_result_links(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/system")
        self.assertEqual(self.client.get("/insert").headers["Location"], "/system")
        self.assertIn(b'href="/detection"', self.client.get("/system").data)
        self.assertIn(b'href="/system"', self.client.get("/detection").data)
        for route in ["/detection/found", "/detection/not-found"]:
            response = self.client.get(route)
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'href="/system"', response.data)
            self.assertIn(b'href="/detection"', response.data)

    def test_watermark_download_and_detection_results(self):
        original = sample_image()
        self.assertEqual(self.client.get("/download").status_code, 400)
        response = self.upload("/insert_submit", original, "sample.PNG")
        self.assertEqual(response.status_code, 200)
        download = self.client.get("/download")
        self.assertEqual(download.status_code, 200)
        self.assertIn("sample.PNG", download.headers["Content-Disposition"])
        self.assertIs(detector.detect_watermark_bytes(download.data, "sample.png"), True)
        for content, destination, heading in [
            (original, "/detection/not-found", b"<h3>No watermark found</h3>"),
            (download.data, "/detection/found", b"<h3>Watermark found</h3>"),
        ]:
            with self.subTest(result=destination):
                response = self.upload("/detection", content)
                self.assertEqual(response.status_code, 303)
                self.assertEqual(response.headers["Location"], destination)
                self.assertIn(heading, self.client.get(destination).data)
                self.assertEqual(self.client.get("/download").data, download.data)

    def test_progress_and_download_are_scoped_to_each_upload(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        web.app.config["WATERMARK_PROGRESS_ROOT"] = Path(directory.name)
        job_id = "a" * 32
        url = "/watermark-progress/" + job_id
        observations = []
        self.assertEqual(self.client.get(url).status_code, 404)

        def observe(data, filename, *, progress):
            def report(percent, message):
                progress(percent, message)
                snapshot = self.client.get(url)
                self.assertEqual(snapshot.json, {"percent": percent, "message": message})
                self.assertTrue(snapshot.cache_control.no_store)
                self.assertEqual(self.client.get(url + "/download").status_code, 404)
                observations.append(percent)

            return wm.watermark_bytes(data, filename, progress=report)

        with patch.object(web, "watermark_bytes", side_effect=observe):
            first = self.client.post("/insert_submit", headers={"X-Watermark-Job": job_id},
                                     data={"user-file": (BytesIO(sample_image()), "first.png")})
        second = self.client.post("/insert_submit", headers={"X-Watermark-Job": "b" * 32},
                                  data={"user-file": (BytesIO(sample_image(size=(80, 64))), "second.png")})
        self.assertEqual(observations, [10, 35, 80])
        self.assertEqual(self.client.get(url).json["percent"], 100)
        self.assertEqual(first.json["download_url"], url + "/download")
        for response, filename in ((first, "first.png"), (second, "second.png")):
            download = self.client.get(response.json["download_url"])
            self.addCleanup(download.close)
            self.assertIn(filename, download.headers["Content-Disposition"])
            self.assertTrue(detector.detect_watermark_bytes(download.data, filename))
        self.assertEqual(self.client.get("/download").status_code, 400)

    def test_failed_progress_upload_has_no_download(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        web.app.config["WATERMARK_PROGRESS_ROOT"] = Path(directory.name)
        job_id = "a" * 32
        response = self.client.post("/insert_submit", headers={"X-Watermark-Job": job_id},
                                    data={"user-file": (BytesIO(b"invalid image"), "broken.png")})
        self.assertEqual(response.status_code, 400)
        self.assertIn("message", response.json)
        self.assertEqual(self.client.get(f"/watermark-progress/{job_id}").status_code, 404)
        self.assertEqual(self.client.get(f"/watermark-progress/{job_id}/download").status_code, 404)

    def test_invalid_uploads_and_download_state(self):
        for route in ["/insert_submit", "/detection"]:
            with self.subTest(route=route):
                self.assertEqual(self.client.post(route).status_code, 400)
                multiple = {"user-file": [(BytesIO(sample_image()), "a.png"), (BytesIO(sample_image()), "b.png")]}
                self.assertEqual(self.client.post(route, data=multiple).status_code, 400)
                self.assertEqual(self.upload(route, sample_image(), "").status_code, 400)
                for name, data in [("notes.txt", b"text"), ("empty.png", b""), ("broken.png", b"bad image")]:
                    self.assertEqual(self.upload(route, data, name).status_code, 400)
        self.assertEqual(self.upload("/insert_submit", sample_image()).status_code, 200)
        saved = self.client.get("/download").data
        response = self.upload("/detection", b"bad image")
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("Location", response.headers)
        self.assertEqual(self.client.get("/download").data, saved)
        response = self.upload("/insert_submit", b"text", "notes.txt")
        self.assertIn(b"Unsupported File Type", response.data)
        self.assertEqual(self.client.get("/download").status_code, 400)

    def test_file_size_boundary_with_scaled_limits(self):
        # Use a 1 MiB cap to check real multipart parsing without allocating
        # 500 MiB. Media processors are mocked only for this boundary test.
        cap = 1024 * 1024
        web.app.config["MAX_FILE_SIZE"] = cap
        web.app.config["MAX_CONTENT_LENGTH"] = cap + 1024 * 1024
        for route, name, returned, accepted in [
            ("/insert_submit", "watermark_bytes", b"marked", 200),
            ("/detection", "detect_watermark_bytes", True, 303),
        ]:
            for size in [cap - 1, cap, cap + 1]:
                with self.subTest(route=route, size=size):
                    with patch.object(web, name, return_value=returned) as processor:
                        response = self.upload(route, b"x" * size)
                        self.assertEqual(response.status_code, accepted if size <= cap else 413)
                        if size <= cap:
                            processor.assert_called_once()
                            self.assertEqual(len(processor.call_args.args[0]), size)
                        else:
                            processor.assert_not_called()

    def test_oversized_request_headers_return_413(self):
        limit = web.app.config["MAX_CONTENT_LENGTH"]
        for route in ["/insert_submit", "/detection"]:
            with self.subTest(route=route):
                response = self.client.post(
                    route, input_stream=BytesIO(b""),
                    content_type="multipart/form-data; boundary=test",
                    environ_overrides={"CONTENT_LENGTH": str(limit + 1)},
                )
                self.assertEqual(response.status_code, 413)
                self.assertIn(b"500 MiB", response.data)


    def test_tester_navigation_and_start(self):
        self.assertIn(b'href="/tester"', self.client.get("/system").data)
        self.assertIn(b'href="/tester"', self.client.get("/detection").data)
        page = self.client.get("/tester")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Run automatic tester", page.data)
        run_id = "a" * 32
        with patch.object(web, "start_tester_run", return_value=run_id) as start:
            for mode in ("full", "quick"):
                response = self.client.post("/tester/run", data={"mode": mode})
                self.assertEqual(response.status_code, 303)
                self.assertEqual(response.headers["Location"], "/tester?run=" + run_id)
                start.assert_called_with(mode)
            start.reset_mock()
            self.assertEqual(self.client.post("/tester/run", data={"mode": "invalid"}).status_code, 400)
            start.assert_not_called()
        self.assertEqual(self.client.get("/tester/run").status_code, 405)
        self.assertEqual(self.client.get("/tester?run=invalid").status_code, 404)

    def test_tester_results_and_report(self):
        run_id = "b" * 32
        for status in ("running", "passed", "failed", "error"):
            with self.subTest(status=status):
                record = {
                    "id": run_id, "mode": "full", "status": status,
                    "message": "A tester result", "report": None,
                    "output": "<script>untrusted test output</script>",
                }
                with patch.object(web, "get_tester_run", return_value=record):
                    response = self.client.get("/tester?run=" + run_id)
                    self.assertEqual(response.status_code, 200)
                    self.assertNotIn(b"<script>untrusted test output</script>", response.data)
                    self.assertIn(b'href="/system"', response.data)
                    self.assertIn(b'href="/detection"', response.data)
                    self.assertEqual(b'http-equiv="refresh"' in response.data, status == "running")
                    report = self.client.get("/tester/report/" + run_id)
                    self.assertEqual(report.status_code, 200)
                    self.assertEqual(report.json["status"], status)
                    self.assertIn("attachment", report.headers["Content-Disposition"])


class ConfigurationTests(unittest.TestCase):
    def test_flask_and_nginx_size_settings_agree(self):
        self.assertEqual(web.app.config["MAX_FILE_SIZE"], 500 * 1024 * 1024)
        request_limit = web.app.config["MAX_CONTENT_LENGTH"]
        self.assertEqual(request_limit, 501 * 1024 * 1024)
        config = PROJECT_ROOT / ".platform/nginx/conf.d/client_max_body_size.conf"
        text = config.read_text(encoding="utf-8")
        directives = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
        match = re.search(r"\bclient_max_body_size\s+(\d+)[mM]\s*;", directives)
        self.assertIsNotNone(match, "nginx upload limit directive is missing")
        self.assertEqual(int(match.group(1)) * 1024 * 1024, request_limit)
        self.assertFalse(text.startswith("\ufeff"), "nginx config must not start with a BOM")

    def test_wsgi_entry_point(self):
        # The deployment module opens its databases at import time. Start a
        # fresh interpreter so this check cannot reuse the server's databases.
        check = """
import json
from application import application
from werkzeug.test import Client

client = Client(application)
print(json.dumps({
    "home": client.get("/", buffered=True).headers.get("Location"),
    "watermark_page": client.get("/system", buffered=True).status_code,
    "progress_script": client.get("/assets/watermark-progress.js", buffered=True).status_code,
    "health": client.get("/system/health", buffered=True).json["status"],
    "tester_routes": list(client.get("/tester/openapi.json", buffered=True).json["paths"]),
}))
"""
        with tempfile.TemporaryDirectory(prefix="watermark-wsgi-tests-") as directory:
            root = Path(directory)
            env = {
                **os.environ,
                "SYSTEM_STATE_DB": str(root / "system.sqlite3"),
                "TESTER_STATE_DB": str(root / "tester.sqlite3"),
            }
            result = subprocess.run(
                [sys.executable, "-B", "-c", check], cwd=PROJECT_ROOT, env=env,
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        endpoints = json.loads(result.stdout)
        self.assertEqual(endpoints["home"], "/system")
        self.assertEqual(endpoints["watermark_page"], 200)
        self.assertEqual(endpoints["progress_script"], 200)
        self.assertEqual(endpoints["health"], "ok")
        self.assertIn("/test/run", endpoints["tester_routes"])



class CommandLineTests(unittest.TestCase):
    def test_watermark_and_detection_commands(self):
        with tempfile.TemporaryDirectory(prefix="watermark-cli-tests-") as directory:
            source, output = Path(directory) / "original.png", Path(directory) / "marked.png"
            source.write_bytes(sample_image())
            commands = [
                ("watermark.py", [str(source), str(output)], 0, "Watermarked file saved"),
                ("detection.py", [str(output)], 0, "Watermark found"),
                ("detection.py", [str(source)], 0, "No watermark found"),
                ("watermark.py", [str(source), str(output)], 1, ""),
                ("detection.py", [str(Path(directory) / "missing.png")], 2, ""),
            ]
            for script, args, code, message in commands:
                with self.subTest(command=script, expected=code, message=message):
                    result = subprocess.run(
                        [sys.executable, "-B", str(PROJECT_ROOT / script), *args],
                        capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                    self.assertIn(message, result.stdout)
            self.assertIs(detector.detect_watermark_file(output), True)


class MediaTests(unittest.TestCase):
    """Exercise real audio/video encoding and the public detection interfaces."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="watermark-media-tests-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def _ffmpeg(self, args):
        executable = imageio_ffmpeg.get_ffmpeg_exe()
        result = subprocess.run(
            [executable, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
             *map(str, args)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=60, check=False,
        )
        self.assertEqual(
            result.returncode, 0,
            "FFmpeg failed: " + result.stderr.decode("utf-8", errors="replace")[-1500:],
        )
        return result.stdout

    def _roundtrip(self, source):
        original = source.read_bytes()
        self.assertIs(detector.detect_watermark_bytes(original, source.name), False)
        marked = wm.watermark_bytes(original, source.name)
        self.assertNotEqual(marked, original)
        self.assertEqual(source.read_bytes(), original, "The original file changed")
        self.assertIs(detector.detect_watermark_bytes(marked, source.name), True)
        output = self.root / (source.stem + "_marked" + source.suffix)
        output.write_bytes(marked)
        self.assertIs(detector.detect_watermark_file(output), True)
        # Decode the complete output, not just the prefix/frame used by detection.
        self._ffmpeg(["-i", output, "-f", "null", "-"])
        return output

    def _video_timing_and_audio_tracks(self, path):
        index = self._ffmpeg([
            "-i", path, "-map", "0:v:0", "-map", "0:a?", "-c:a", "copy",
            "-vf", "scale=2:2", "-c:v", "rawvideo", "-fps_mode:v", "passthrough",
            "-enc_time_base:v", "filter", "-f", "framecrc", "pipe:1",
        ]).decode("ascii").splitlines()
        time_base = next(Fraction(line.split()[-1]) for line in index if line.startswith("#tb 0:"))
        timestamps = [int(line.split(",")[2]) * time_base for line in index if line.startswith("0,")]
        audio_tracks = sum(line.startswith("#media_type ") and line.endswith(": audio") for line in index)
        return timestamps, audio_tracks

    def _audible_onset(self, path):
        pcm = self._ffmpeg([
            "-i", path, "-map", "0:a:0", "-ac", "1",
            "-af", "aresample=48000:async=1:first_pts=0,lowpass=f=2500",
            "-f", "s16le", "pipe:1",
        ])
        samples = np.frombuffer(pcm, dtype="<i2")
        block_size = 480
        blocks = samples[:len(samples) // block_size * block_size].reshape(-1, block_size)
        active = np.flatnonzero(blocks.std(axis=1) > 1000)
        self.assertGreater(len(active), 0, "The soundtrack has no audible test tone.")
        return int(active[0]) / 100

    def test_audio_formats(self):
        cases = [
            (".m4a", "aac", "ipod"),
            (".mp3", "libmp3lame", "mp3"),
            (".wav", "pcm_s16le", "wav"),
        ]
        # The nearby 1250 Hz tone catches carrier-analysis regressions that
        # a simple low-frequency tone would not reveal.
        for frequency in (440, 1250):
            for suffix, codec, muxer in cases:
                with self.subTest(extension=suffix, frequency=frequency):
                    source = self.root / (f"audio_{frequency}" + suffix)
                    self._ffmpeg([
                        "-f", "lavfi", "-i",
                        f"sine=frequency={frequency}:sample_rate=48000:duration=1.6",
                        "-af", "adelay=4340:all=1",
                        "-ac", "2", "-c:a", codec, "-f", muxer, source,
                    ])
                    self._roundtrip(source)

    def test_mp3_ultrasonic_retry_handles_hot_and_dense_audio(self):
        fixtures = (
            "aevalsrc=0.999*sgn(sin(2*PI*563*t)):s=48000:d=5",
            "anoisesrc=sample_rate=48000:amplitude=0.85:d=2:color=white:seed=1618",
        )
        for index, fixture in enumerate(fixtures):
            with self.subTest(fixture=fixture):
                source = self.root / f"hard_to_encode_{index}.mp3"
                self._ffmpeg([
                    "-f", "lavfi", "-i", fixture, "-c:a", "libmp3lame", "-b:a", "192k", source,
                ])
                pcm = self._ffmpeg([
                    "-i", source, "-map", "0:a:0", "-ar", "48000", "-f", "f32le", "pipe:1",
                ])
                original = np.frombuffer(pcm, dtype="<f4").astype(np.float64)
                attempts = []
                run_ffmpeg = wm._run_ffmpeg

                def capture_encode(args):
                    if "libmp3lame" in args:
                        prepared, _ = wm._read_pcm(Path(args[1]))
                        attempts.append(prepared.ravel())
                    return run_ffmpeg(args)

                with patch.object(wm, "_run_ffmpeg", side_effect=capture_encode):
                    self._roundtrip(source)

                self.assertTrue(attempts)
                ceiling = max(1.0, np.max(np.abs(original)))
                audible = np.fft.rfftfreq(original.size, 1 / 48000) <= 20_000
                for prepared in attempts:
                    self.assertLessEqual(np.max(np.abs(prepared)), ceiling)
                    spectrum = np.fft.rfft(prepared - original)
                    spectrum[~audible] = 0
                    residual = np.fft.irfft(spectrum, n=original.size)
                    self.assertLess(np.sqrt(np.mean(np.square(residual))), 0.00002)

    def test_audio_marker_uses_louder_passage_and_skips_quiet_blocks(self):
        # A viable softer passage precedes the loudest one, which contains a pause.
        time = np.arange(48000 * 5) / 48000
        level = np.select(
            [(time >= 0.4) & (time < 1.8), (time >= 2.4) & (time < 4.0)],
            [0.065, 0.24],
            default=0.003,
        )
        pause = (time >= 3.10) & (time < 3.14)
        level[pause] = 0
        pcm = (32768 * level * np.sin(2 * np.pi * 440 * time)).astype("<i2")
        source = self.root / "source.wav"
        with wave.open(str(source), "wb") as audio:
            audio.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            audio.writeframes(pcm.tobytes())

        output = self._roundtrip(source)
        original, _ = wm._read_pcm(source)
        marked, _ = wm._read_pcm(output)
        self.assertEqual(len(marked), len(original))
        change = (marked - original).ravel()
        delta = np.abs(change)
        loud = (time >= 2.4) & (time < 4.0)
        self.assertTrue(np.any(delta[loud] > 0))
        self.assertTrue(np.all(delta[~loud | pause] == 0))
        source_blocks = original.reshape(-1, 960)
        budget = np.minimum(0.12 * source_blocks.std(axis=1), 0.025)
        np.testing.assert_array_less(delta.reshape(-1, 960).max(axis=1),
                                     budget + 1 / 32768)
        spectrum = np.abs(np.fft.rfft(change)) ** 2
        frequencies = np.fft.rfftfreq(change.size, 1 / 48000)
        self.assertLess(spectrum[frequencies <= 20_000].sum(), 0.0001 * spectrum.sum())

    def test_audio_marker_avoids_clipping_distortion(self):
        source = self.root / "near_full_scale.wav"
        self._ffmpeg([
            "-f", "lavfi", "-i", "aevalsrc=0.99*sin(2*PI*440*t):s=48000:d=1.6",
            "-c:a", "pcm_s16le", source,
        ])
        output = self._roundtrip(source)
        original, _ = wm._read_pcm(source)
        marked, _ = wm._read_pcm(output)
        change = (marked - original).ravel()
        energy = np.abs(np.fft.rfft(change)) ** 2
        frequencies = np.fft.rfftfreq(change.size, 1 / 48000)
        self.assertLess(energy[frequencies <= 20_000].sum(), 0.0001 * energy.sum())

    def test_audio_marker_suppresses_competing_carriers(self):
        bits = np.unpackbits(np.frombuffer(bytes.fromhex("a6d35c9e71b48f02"), dtype=np.uint8))
        pairs = np.array(wm._ULTRASONIC_AUDIO_PAIRS)
        time = np.arange(960) / 48000
        competing = np.sin(2 * np.pi * pairs[:, 1 - bits, None] * time).sum(axis=0)
        base = 0.07 * np.sin(2 * np.pi * 400 * time)
        pcm = (32768 * (base + 0.00175 * competing)).astype("<i2")
        source = self.root / "competing.wav"
        with wave.open(str(source), "wb") as audio:
            audio.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            audio.writeframes(pcm.tobytes())

        self._roundtrip(source)

    def test_detection_recognizes_earlier_audio_markers(self):
        bits = np.unpackbits(np.frombuffer(bytes.fromhex("a6d35c9e71b48f02"), dtype=np.uint8))
        time = np.arange(960) / 48000
        for pair in ((1200, 2200), (600, 900), (1050, 1450), (1500, 1850)):
            with self.subTest(pair=pair):
                frequencies = np.array(pair)[bits]
                pcm = (262 * np.sin(2 * np.pi * frequencies[:, None] * time)).astype("<i2")
                source = self.root / "earlier_marker.wav"
                with wave.open(str(source), "wb") as output:
                    output.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
                    output.writeframes(pcm.tobytes())
                self.assertTrue(detector.detect_watermark_file(source))
                self.assertFalse(wm._audio_has_watermark(source, allow_original=False))

    def test_audio_marker_requires_a_usable_passage(self):
        cases = (
            ("sine=frequency=440:sample_rate=48000:duration=0.08", "at least 1.28 seconds"),
            ("anullsrc=r=48000:cl=mono", "enough sound"),
        )
        for fixture, message in cases:
            with self.subTest(fixture=fixture):
                source = self.root / "unusable.wav"
                output = self.root / "unusable_marked.wav"
                self._ffmpeg(["-f", "lavfi", "-i", fixture, "-t", "2", "-c:a", "pcm_s16le", source])
                with self.assertRaisesRegex(wm.WatermarkError, message):
                    wm.watermark_file(source, output)
                self.assertFalse(output.exists())
                self.assertFalse(detector.detect_watermark_file(source))

    def test_invalid_audio_and_video_are_errors(self):
        for suffix in (".wav", ".mp4"):
            with self.subTest(extension=suffix):
                with self.assertRaises(wm.WatermarkError):
                    detector.detect_watermark_bytes(b"invalid media", "broken" + suffix)
                with self.assertRaises(wm.WatermarkError):
                    wm.watermark_bytes(b"invalid media", "broken" + suffix)

    def test_stock_video_roundtrips(self):
        fixtures = stock_fixtures(wm.VIDEO_EXTENSIONS)
        self.assertTrue(fixtures, f"No stock videos found in {FIXTURE_DIR}")
        for source in fixtures:
            with self.subTest(fixture=source.name):
                output = self._roundtrip(source)
                if source.name == "deer-creek-falls.mp4":
                    self.assertTrue(wm._audio_has_watermark(output, allow_original=False))

    def test_variable_rate_video_preserves_frame_times_and_first_audio(self):
        source = self.root / "variable_rate.mp4"
        self._ffmpeg([
            "-f", "lavfi", "-i", "testsrc2=size=96x64:rate=25:duration=2.4",
            "-itsoffset", "0.35", "-f", "lavfi", "-i",
            "sine=frequency=440:sample_rate=48000:duration=1.6",
            "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=2.4",
            "-map", "0:v:0", "-map", "1:a:0", "-map", "2:a:0",
            "-vf", r"select=not(mod(n\,5))+eq(mod(n\,5)\,2)",
            "-fps_mode:v", "passthrough", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", source,
        ])
        output = self._roundtrip(source)
        original_times, original_tracks = self._video_timing_and_audio_tracks(source)
        marked_times, marked_tracks = self._video_timing_and_audio_tracks(output)
        self.assertEqual(original_tracks, 2)
        self.assertEqual(marked_tracks, 1)
        self.assertEqual(len(original_times), 24)
        intervals = {later - earlier for earlier, later in zip(original_times, original_times[1:])}
        self.assertGreater(len(intervals), 1)
        self.assertEqual(marked_times, original_times)
        original_onset = self._audible_onset(source)
        self.assertAlmostEqual(original_onset, 0.35, delta=0.02)
        self.assertAlmostEqual(self._audible_onset(output), original_onset, delta=0.011)
        self.assertTrue(wm._audio_has_watermark(output, allow_original=False))

    def test_rotated_odd_video_preserves_display_orientation_and_has_no_audio(self):
        original = self.root / "odd_dimensions.mp4"
        self._ffmpeg([
            "-f", "lavfi", "-i", "testsrc=size=95x63:rate=25:duration=0.48",
            "-c:v", "libx264", "-pix_fmt", "yuv444p", original,
        ])
        rotated = self.root / "rotated.mp4"
        self._ffmpeg(["-display_rotation:v:0", "90", "-i", original, "-c:v", "copy", rotated])
        output = self._roundtrip(rotated)
        for path, size in ((rotated, (63, 95)), (output, (64, 96))):
            with self.subTest(path=path.name):
                png = self._ffmpeg([
                    "-i", path, "-map", "0:v:0", "-frames:v", "1",
                    "-c:v", "png", "-f", "image2pipe", "pipe:1",
                ])
                with Image.open(BytesIO(png)) as frame:
                    self.assertEqual(frame.size, size)
                _, audio_tracks = self._video_timing_and_audio_tracks(path)
                self.assertEqual(audio_tracks, 0)

    def test_video_detector_recognizes_visible_legacy_marker(self):
        signature = np.unpackbits(np.frombuffer(bytes.fromhex("a6d35c9e71b48f02"), dtype=np.uint8))
        marker = signature.reshape(8, 8).repeat(4, axis=0).repeat(4, axis=1)
        frame = np.full((64, 96), 127, dtype=np.uint8)
        frame[:32, :32] = marker * 255
        still = self.root / "legacy_marker.png"
        Image.fromarray(frame).save(still)
        source = self.root / "legacy_marker.mp4"
        self._ffmpeg([
            "-framerate", "25", "-i", still, "-frames:v", "1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", source,
        ])
        self.assertFalse(wm._video_has_layers(source))
        self.assertTrue(detector.detect_watermark_file(source))

    def test_video_formats_and_optional_audio(self):
        cases = [
            (".mp4", "libx264", "mp4", "aac"),
            (".avi", "mpeg4", "avi", "libmp3lame"),
            (".mov", "libx264", "mov", "aac"),
            (".mpg", "mpeg2video", "mpeg", "mp2"),
            (".mpeg", "mpeg2video", "mpeg", "mp2"),
            (".mpeg2", "mpeg2video", "mpeg", "mp2"),
            (".mpeg-2", "mpeg2video", "mpeg", "mp2"),
            (".m2v", "mpeg2video", "mpeg2video", None),
        ]
        width, height = 96, 64
        reserved = wm._fib_reserved(width, height)
        for suffix, codec, muxer, audio_codec in cases:
            durations = [0, 2] if audio_codec else [0]
            if suffix == ".mp4":
                durations.append(0.4)
            for audio_duration in durations:
                with self.subTest(extension=suffix, audio_duration=audio_duration):
                    # Frame-rate conversion must not duplicate the Fibonacci mark.
                    input_rate = 12 if suffix == ".mpg" and not audio_duration else 25
                    duration = audio_duration or (1 if input_rate == 12 else 0.4)
                    frames = round(25 * duration)
                    with_audio = audio_duration > 0
                    source = self.root / (f"video_{int(with_audio)}" + suffix)
                    args = [
                        "-f", "lavfi", "-i",
                        f"testsrc2=size=96x64:rate={input_rate}:duration={duration}",
                    ]
                    if with_audio:
                        args += [
                            "-f", "lavfi", "-i",
                            f"sine=frequency=440:sample_rate=48000:duration={duration}",
                            "-c:a", audio_codec,
                        ]
                    if input_rate == 12:
                        args += ["-strict", "unofficial"]
                    args += ["-c:v", codec, "-pix_fmt", "yuv420p", "-f", muxer, source]
                    self._ffmpeg(args)
                    output = self._roundtrip(source)
                    raw = self._ffmpeg([
                        "-i", output, "-map", "0:v:0", "-fps_mode", "passthrough",
                        "-pix_fmt", "yuv420p", "-f", "rawvideo", "pipe:1",
                    ])
                    luma_size = width * height
                    frame_size = luma_size * 3 // 2
                    self.assertEqual(len(raw), frame_size * frames)
                    for frame in range(frames):
                        plane = np.frombuffer(
                            raw, np.uint8, count=luma_size, offset=frame * frame_size
                        ).reshape(height, width)
                        self.assertTrue(wm.detect_wavelet_plane(
                            plane, step=wm._VIDEO_WAVELET_STEP
                        )["detected"], f"missing Haar watermark at frame {frame}")
                        self.assertEqual(wm.detect_fib_plane(plane, reserved), frame == 0)
                    if with_audio:
                        self.assertEqual(wm._audio_has_watermark(output), duration >= 1.28)
