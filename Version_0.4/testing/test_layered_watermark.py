"""Blind round-trip and independent survival checks for the two-layer workflow."""
from io import BytesIO
import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image

from fibPixelsWatermark import embed_watermark, detect_watermark
from layered_watermark import apply_layered_watermark, detect_layered_watermark
from wavelet_watermark import apply_wavelet_watermark
from watermark import watermark_bytes, image_watermark_layers, has_watermark, WatermarkError


class LayeredTests(unittest.TestCase):
    def test_png_patterns_modes_sizes_and_alpha(self):
        rng = np.random.default_rng(46)
        for size in ((16, 16), (16, 80), (80, 16), (17, 25), (99, 81)):
            for mode in ('L', 'RGB', 'RGBA'):
                for style in ('black', 'white', 'noise', 'gradient'):
                    with self.subTest(size=size, mode=mode, style=style):
                        w, h = size
                        shape = (h, w) if mode == 'L' else (h, w, len(mode))
                        array = rng.integers(0, 256, shape, dtype=np.uint8)
                        if style in ('black', 'white'):
                            array[...] = 0 if style == 'black' else 255
                        elif style == 'gradient':
                            row = np.linspace(0, 255, w, dtype=np.uint8)
                            array[...] = row[None, :] if mode == 'L' else row[None, :, None]
                        source = Image.fromarray(array)
                        before = source.tobytes()
                        self.assertFalse(detect_layered_watermark(w, h, source, key='test')['detected'])
                        marked = apply_layered_watermark(w, h, source, key='test')
                        output = BytesIO()
                        marked.save(output, 'PNG')
                        result = detect_layered_watermark(w, h, output.getvalue(), key='test')
                        self.assertTrue(result['both_detected'])
                        self.assertEqual(result['fibonacci']['agreement'], 1)
                        self.assertEqual(result['wavelet']['agreement'], 1)
                        self.assertEqual(source.tobytes(), before)
                        if mode != 'L':
                            self.assertEqual(source.getchannel('G').tobytes(), marked.getchannel('G').tobytes())
                        if mode == 'RGBA':
                            self.assertEqual(source.getchannel('A').tobytes(), marked.getchannel('A').tobytes())

    def test_one_layer_removed_other_survives_and_wrong_key(self):
        source = Image.new('RGB', (16, 16), (120, 130, 140))
        marked = apply_layered_watermark(16, 16, source, key='test')
        for channel, survivor, removed in (('R', 'wavelet', 'fibonacci'), ('B', 'fibonacci', 'wavelet')):
            damaged = Image.merge('RGB', tuple(
                source.getchannel(c) if c == channel else marked.getchannel(c)
                for c in 'RGB'))
            result = detect_layered_watermark(16, 16, damaged, key='test')
            self.assertTrue(result['detected'])
            self.assertFalse(result['both_detected'])
            self.assertTrue(result[survivor]['detected'])
            self.assertFalse(result[removed]['detected'])
        wrong = detect_layered_watermark(16, 16, marked, key='wrong')
        self.assertFalse(wrong['fibonacci']['detected'])
        self.assertTrue(wrong['wavelet']['detected'])

    def test_embedding_order_and_standalone_detectors(self):
        source = Image.new('RGB', (16, 16), 'white')
        wavelet_first = apply_wavelet_watermark(16, 16, source)
        reversed_order = embed_watermark(wavelet_first, 'test', channel=0)
        forward_order = apply_layered_watermark(16, 16, source, key='test')
        self.assertEqual(forward_order.tobytes(), reversed_order.tobytes())
        self.assertTrue(detect_watermark(forward_order, 'test', channel=0).detected)

    def test_service_encoded_layers_and_configuration(self):
        for fmt, ext in (('PNG', '.png'), ('JPEG', '.jpg'), ('JPEG', '.jpeg')):
            source = BytesIO()
            Image.new('RGB', (64, 64), (120, 140, 160)).save(source, fmt)
            with patch.dict('os.environ', {'WATERMARK_FIB_KEY': 'configured-test-key'}):
                marked = watermark_bytes(source.getvalue(), 'input' + ext)
                self.assertTrue(image_watermark_layers(marked, 'output' + ext)['both_detected'])
                self.assertTrue(has_watermark(marked, 'output' + ext))
            with patch.dict('os.environ', {'WATERMARK_FIB_KEY': 'wrong-key'}):
                self.assertFalse(image_watermark_layers(marked, 'output' + ext)['fibonacci']['detected'])
        # Both signatures must pass post-encoding verification before publication.
        with patch('watermark.image_watermark_layers', return_value={'both_detected': False}):
            with self.assertRaisesRegex(WatermarkError, 'encoding damaged'):
                watermark_bytes(source.getvalue(), 'input.jpeg')

    def test_legacy_and_minimum_dimensions(self):
        legacy = apply_wavelet_watermark(8, 32, Image.new('RGB', (8, 32)))
        self.assertTrue(detect_layered_watermark(8, 32, legacy)['wavelet']['detected'])
        for size in ((8, 32), (15, 32), (32, 15)):
            with self.assertRaisesRegex(ValueError, '16x16'):
                apply_layered_watermark(*size, Image.new('RGB', size))
        result = detect_layered_watermark(8, 8, Image.new('RGB', (8, 8)))
        self.assertFalse(result['detected'])


if __name__ == '__main__':
    unittest.main()
