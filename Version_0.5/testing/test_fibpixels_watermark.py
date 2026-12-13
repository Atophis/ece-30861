"""Regression checks for video FibPixels geometry and compatibility."""

import hashlib
import os
import unittest
from unittest.mock import patch

import numpy as np

from fibPixelsWatermark import (
    _matches_signature, _pattern, detect_fib_plane, embed_fib_plane, findFinalPixels,
)
from watermark import _fib_reserved
from wavelet_watermark import detect_wavelet_plane, embed_wavelet_plane


class FibPixelsTests(unittest.TestCase):
    def test_dotted_spiral_spans_the_frame_at_different_aspect_ratios(self):
        for width, height in ((600, 300), (1920, 1080), (360, 640)):
            with self.subTest(width=width, height=height):
                reserved = _fib_reserved(width, height)
                points = findFinalPixels(width, height, reserved)
                self.assertEqual(points, findFinalPixels(width, height, iter(reserved)))
                self.assertEqual(len(points), 8192)
                self.assertTrue(points.isdisjoint(reserved))
                self.assertTrue(all(0 <= x < width and 0 <= y < height for x, y in points))

                left = sum(x < width / 6 for x, _ in points)
                right = sum(x >= width * 5 / 6 for x, _ in points)
                valley = sum(width * 0.43 < x < width * 0.57 and y < height / 2 for x, y in points)
                eye = sum(width * 0.25 < x < width * 0.31 and height * 0.31 < y < height * 0.39
                          for x, y in points)
                self.assertGreater(left, len(points) * 0.25)
                self.assertGreater(right, len(points) * 0.15)
                self.assertLess(valley, len(points) * 0.02)
                self.assertGreater(eye, 0)

    def test_minimum_frame_can_hold_both_visual_layers(self):
        width, height = 16, 32
        plane = np.full((height, width), 128, dtype=np.uint8)
        reserved = _fib_reserved(width, height)
        points = findFinalPixels(width, height, reserved)
        self.assertEqual(len(points), 256)
        self.assertTrue(points.isdisjoint(reserved))
        embed_wavelet_plane(plane, step=40)
        before = plane.copy()
        self.assertFalse(detect_fib_plane(plane, reserved))
        embed_fib_plane(plane, reserved)
        self.assertTrue(detect_fib_plane(plane, reserved))
        self.assertTrue(detect_wavelet_plane(plane, step=40)["detected"])
        self.assertTrue(all(plane[y, x] == before[y, x] for x, y in reserved))

    @patch.dict(os.environ, {"WATERMARK_FIB_KEY": "aimark-fibonacci-layer-v1"})
    def test_detector_still_accepts_the_previous_narrow_spiral(self):
        width, height = 96, 64
        plane = np.full((height, width), 128, dtype=np.uint8)
        reserved = _fib_reserved(width, height)
        pairs = _pattern(plane, reserved, legacy=True)
        encoded = np.asarray([(*a, *b, chip) for a, b, chip in pairs], dtype="<i4").tobytes()
        self.assertEqual(
            hashlib.sha256(encoded).hexdigest(),
            "f4cad75e3e96662fa5ee1370f983bcc62dc70b2ead2649b8146be7f7a52d0e6f",
        )
        for (ax, ay), (bx, by), chip in pairs:
            plane[ay, ax] = 128 + 24 * chip
            plane[by, bx] = 128 - 24 * chip
        self.assertFalse(_matches_signature(plane, _pattern(plane, reserved)))
        self.assertTrue(detect_fib_plane(plane, iter(reserved)))
