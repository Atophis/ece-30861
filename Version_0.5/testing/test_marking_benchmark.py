"""Tests for the benchmark's accounting, manifest, and independent media oracle."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import httpx
from PIL import Image, PngImagePlugin

from testing import marking_benchmark as bench


def png(color, marked=False):
    output = BytesIO()
    metadata = PngImagePlugin.PngInfo()
    if marked:
        metadata.add_text("example", "marker")
    Image.new("RGB", (8, 8), color).save(output, "PNG", pnginfo=metadata)
    return output.getvalue()


class MarkingBenchmarkTests(unittest.TestCase):
    def test_implementation_label_uses_imported_module_and_preserves_remote_url(self):
        repository_root = Path(__file__).resolve().parents[2]
        expected = Path(bench.media.__file__).resolve().relative_to(repository_root).as_posix()
        self.assertEqual(bench.implementation_label(), expected)
        self.assertEqual(expected, "Version_0.5/system_service/media.py")
        self.assertEqual(
            bench.implementation_label("https://team.example/system"),
            "https://team.example/system",
        )

    def test_manifest_includes_all_formats_and_boundaries(self):
        manifest = list(bench.recipes())
        self.assertEqual(len(manifest), 58)
        self.assertEqual(len({row["name"] for row in manifest}), 58)
        self.assertEqual({row["name"].rsplit(".", 1)[1] for row in manifest}, set(bench.CRITERION))
        self.assertTrue({"30s", "under-half-second", "144p", "4k", "60fps", "4k60",
                         "video with audio track"}.issubset({row.get("boundary") for row in manifest}))

    def test_independent_image_oracle(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            a = bench.decoded_signature(png("red"), "x.png", root)
            b = bench.decoded_signature(png("red", True), "x.png", root)
            c = bench.decoded_signature(png("blue", True), "x.png", root)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_wrong_payload_and_changed_pixels_fail(self):
        system = Mock()
        system.detect.side_effect = [{"detected": False}, {"detected": True,
                                     "payload": "wrong", "mediaKind": "image"}]
        system.embed.return_value = png("blue", True)
        with TemporaryDirectory() as directory, patch.object(bench.base, "source", return_value=png("red")):
            row, _ = bench.positive(system, {"name": "test.png"}, Path(directory))
        self.assertEqual(row["outcome"], "fail")
        self.assertFalse(row["checks"]["payload_recovered"])
        self.assertFalse(row["checks"]["decoded_content_preserved"])

    def test_generation_errors_remain_in_denominator(self):
        with TemporaryDirectory() as directory, patch.object(bench.base, "source", side_effect=OSError("missing")):
            row, raw = bench.positive(Mock(), {"name": "test.wav"}, Path(directory))
        self.assertIsNone(raw)
        summary = bench.summarize([row], [])["AC-01"]
        self.assertEqual(summary["positive_attempts"], 1)
        self.assertEqual(summary["machine_detection_rate"], 0)
        self.assertFalse(summary["automated_checks_pass"])

    def test_manual_review_is_not_claimed_by_automatic_pass(self):
        row = {"criterion": "AC-03", "outcome": "pass", "checks": {"machine_mark_detected": True}}
        summary = bench.summarize([row] * 10, [{"criterion": "AC-03", "outcome": "pass"}])["AC-03"]
        self.assertTrue(summary["automated_checks_pass"])
        self.assertEqual(summary["manual_human_detectability"], "not evaluated")
        self.assertEqual(summary["full_acceptance_status"], "partial")

    def test_remote_rejection_does_not_count_server_failure(self):
        system = Mock()
        request = httpx.Request("POST", "http://test.invalid/watermark-jobs")
        for status, expected in ((400, "pass"), (500, "fail")):
            system.embed.side_effect = httpx.HTTPStatusError("response", request=request,
                                                            response=httpx.Response(status, request=request))
            row = bench.negative(system, "test.wav", b"broken", bench.PAYLOAD, "corrupt", True)
            self.assertEqual(row["outcome"], expected)
