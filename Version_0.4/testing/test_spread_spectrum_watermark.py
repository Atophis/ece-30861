"""Regression checks for coordinate-based spread-spectrum embedding."""
from io import BytesIO
import unittest

import numpy as np
from PIL import Image
from spread_spectrum_watermark import apply_spread_spectrum_watermark as embed
from spread_spectrum_watermark import detect_spread_spectrum_watermark as detect


class SpreadSpectrumTests(unittest.TestCase):
    def test_png_roundtrip_locality_alpha_and_key(self):
        rng = np.random.default_rng(21)
        source_array = rng.integers(0, 256, (40, 40, 4), dtype=np.uint8)
        source = Image.fromarray(source_array)
        pixels = {(x, y) for x in range(0, 40, 2) for y in range(0, 40, 2)}
        marked = embed(source, pixels, key='example-key')
        modified = np.array(marked)
        np.testing.assert_array_equal(np.array(source), source_array)
        np.testing.assert_array_equal(modified[:, :, [0, 1, 3]], source_array[:, :, [0, 1, 3]])
        difference = modified[:, :, 2].astype(int) - source_array[:, :, 2].astype(int)
        self.assertLessEqual(np.abs(difference).max(), 1)
        self.assertTrue(all((int(x), int(y)) in pixels for y, x in np.argwhere(difference)))
        saved = BytesIO()
        marked.save(saved, format='PNG')
        self.assertTrue(detect(saved.getvalue(), source, pixels, key='example-key')['detected'])
        self.assertFalse(detect(source, source, pixels, key='example-key')['detected'])
        self.assertFalse(detect(marked, source, pixels, key='wrong-key')['detected'])
        np.testing.assert_array_equal(np.array(embed(source, sorted(pixels, reverse=True), key='example-key')), modified)

    def test_saturated_and_transparent_images(self):
        pixels = {(x, y) for x in range(16) for y in range(16)}
        for value in (0, 255):
            source = Image.new('RGBA', (16, 16), (value, value, value, 0))
            marked = embed(source, pixels, key='test')
            self.assertTrue(detect(marked, source, pixels, key='test')['detected'])
            self.assertEqual(marked.getchannel('A').getextrema(), (0, 0))

    def test_validation(self):
        source = Image.new('RGB', (16, 16))
        for pixels in (set(), {(16, 0)}, {(-1, 0)}, [(1.5, 2)], [{1, 2}]):
            with self.assertRaises(ValueError):
                embed(source, pixels, key='test')
        with self.assertRaises(ValueError):
            embed(source, {(1, 1)}, key='')
        with self.assertRaises(ValueError):
            embed(source, {(1, 1)}, key='test', strength=0)
        with self.assertRaises(ValueError):
            detect(source, Image.new('RGB', (8, 8)), {(1, 1)}, key='test')


if __name__ == '__main__':
    unittest.main()
