"""Checks for the standalone Haar watermark functions."""
import unittest
from io import BytesIO
import numpy as np
from PIL import Image
from wavelet_watermark import apply_wavelet_watermark, detect_wavelet_watermark


class WaveletTests(unittest.TestCase):
    def test_round_trip_and_distortion(self):
        rng = np.random.default_rng(42)
        for mode in ('RGB', 'RGBA'):
            array = rng.integers(0, 256, (81, 99, 3), dtype=np.uint8)
            if mode == 'RGBA':
                array = np.dstack((array, np.full((81, 99), 255, dtype=np.uint8)))
                array[:4, :, 3] = 0
            original = Image.fromarray(array)
            marked = apply_wavelet_watermark(99, 81, original)
            output = BytesIO()
            marked.save(output, format='PNG')
            self.assertTrue(detect_wavelet_watermark(99, 81, output.getvalue())['detected'])
            np.testing.assert_array_equal(np.array(original), array)
            np.testing.assert_array_equal(np.array(marked)[:, :, :2], array[:, :, :2])
            if mode == 'RGBA':
                np.testing.assert_array_equal(np.array(marked)[:, :, 3], array[:, :, 3])
            difference = np.array(marked).astype(float) - array.astype(float)
            self.assertLess(np.mean(difference ** 2), 4)

    def test_flat_images(self):
        for color in ('black', 'white', 'gray'):
            source = Image.new('RGB', (64, 64), color)
            self.assertFalse(detect_wavelet_watermark(64, 64, source)['detected'])
            marked = apply_wavelet_watermark(64, 64, source)
            self.assertTrue(detect_wavelet_watermark(64, 64, marked)['detected'])

    def test_media_entry_points(self):
        from watermark import watermark_bytes, has_watermark, WatermarkError
        from detection import detect_watermark_bytes
        for fmt, suffix in (("PNG", ".png"), ("JPEG", ".jpg")):
            original = Image.new("RGB", (64, 64), (120, 140, 160))
            source = BytesIO()
            original.save(source, format=fmt)
            self.assertFalse(detect_watermark_bytes(source.getvalue(), "input" + suffix))
            marked = watermark_bytes(source.getvalue(), "input" + suffix)
            self.assertTrue(detect_watermark_bytes(marked, "input" + suffix))
            self.assertTrue(has_watermark(marked, "input" + suffix))
            with Image.open(BytesIO(marked)) as decoded:
                self.assertEqual(decoded.format, fmt)
                self.assertEqual(decoded.size, original.size)
        with self.assertRaises(WatermarkError):
            detect_watermark_bytes(b"invalid", "bad.png")
        tiny = BytesIO()
        Image.new("RGB", (8, 8)).save(tiny, format="PNG")
        self.assertFalse(detect_watermark_bytes(tiny.getvalue(), "tiny.png"))
        with self.assertRaises(WatermarkError):
            watermark_bytes(tiny.getvalue(), "tiny.png")

    def test_minimum_capacity_and_transparency(self):
        from watermark import watermark_bytes
        from detection import detect_watermark_bytes
        for size in ((16, 16), (16, 32), (17, 17)):
            for alpha in (0, 128, 255):
                with self.subTest(size=size, alpha=alpha):
                    source = Image.new("RGBA", size, (80, 100, 120, alpha))
                    encoded = BytesIO()
                    source.save(encoded, format="PNG")
                    self.assertFalse(detect_watermark_bytes(encoded.getvalue(), "input.png"))
                    marked = watermark_bytes(encoded.getvalue(), "input.png")
                    self.assertTrue(detect_watermark_bytes(marked, "input.png"))
                    with Image.open(BytesIO(marked)) as result:
                        np.testing.assert_array_equal(np.array(result)[:, :, 3], np.array(source)[:, :, 3])
                        self.assertEqual(result.size, size)
        with self.assertRaises(ValueError):
            apply_wavelet_watermark(14, 18, Image.new("RGBA", (14, 18)))

    def test_reconstructed_coefficient_margins(self):
        from wavelet_watermark import _detail, _locations, _STEP, _MIN_MARGIN, _SIGNATURE
        rng = np.random.default_rng(123)
        sources = [Image.new("RGB", (16, 16), color) for color in ("black", "white")]
        sources.append(Image.fromarray(rng.integers(0, 256, (16, 16, 3), dtype=np.uint8)))
        for source in sources:
            marked = apply_wavelet_watermark(16, 16, source)
            stored = BytesIO()
            marked.save(stored, format="PNG")
            with Image.open(BytesIO(stored.getvalue())) as image:
                array = np.array(image)
            for (y, x), bit in zip(_locations(array), _SIGNATURE):
                actual = _detail(array[y:y+2, x:x+2, 2])
                index = int(round(actual / _STEP))
                self.assertEqual(index % 2, bit)
                self.assertGreaterEqual(_STEP / 2 - abs(actual - index * _STEP), _MIN_MARGIN)

    def test_validation(self):
        image = Image.new('RGB', (64, 64))
        with self.assertRaises(ValueError):
            apply_wavelet_watermark(63, 64, image)
        with self.assertRaises(ValueError):
            apply_wavelet_watermark(0, 64, image)
        with self.assertRaises(ValueError):
            apply_wavelet_watermark(8, 8, Image.new('RGB', (8, 8)))


if __name__ == '__main__':
    unittest.main()
