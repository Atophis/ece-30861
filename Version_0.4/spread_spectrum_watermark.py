"""Keyed spatial spread-spectrum watermark at caller-supplied coordinates.

Uses small additive blue-channel changes, not LSB replacement. Detection is
reference-based: retain the original image, coordinate set, key, and strength.
Save as PNG. No guarantee of visual invisibility or resistance to image edits.
"""
from io import BytesIO
import hashlib
import hmac

import numpy as np
from PIL import Image


def _load(source):
    if isinstance(source, Image.Image):
        image = source.copy()
    else:
        if isinstance(source, (bytes, bytearray)):
            source = BytesIO(source)
        with Image.open(source) as opened:
            opened.load()
            image = opened.copy()
    alpha = 'A' in image.getbands() or 'transparency' in image.info
    return image.convert('RGBA' if alpha else 'RGB')


def _parameters(image, pixels, key, strength):
    if isinstance(key, str):
        key = key.encode('utf-8')
    if not isinstance(key, bytes) or not key:
        raise ValueError('key must be nonempty bytes or a string')
    if type(strength) is not int or not 1 <= strength <= 4:
        raise ValueError('strength must be an integer from 1 to 4')
    coordinates = set()
    for point in pixels:
        # A set such as {x, y} cannot identify which value is x.
        if not isinstance(point, (tuple, list)) or len(point) != 2:
            raise ValueError('each pixel must be an ordered (x, y) tuple or list')
        x, y = point
        if type(x) is not int or type(y) is not int:
            raise ValueError('coordinates must be integers')
        if not (0 <= x < image.width and 0 <= y < image.height):
            raise ValueError('pixel coordinate is outside the image')
        coordinates.add((x, y))
    if not coordinates:
        raise ValueError('pixels must contain at least one coordinate')
    # HMAC sorting produces a reproducible keyed permutation independent of
    # input order. Alternating signs keep the total intended change balanced.
    ordered = sorted(coordinates, key=lambda p: (
        hmac.new(key, f'spread-spectrum-v1:{p[0]}:{p[1]}'.encode(), hashlib.sha256).digest(), p))
    return ordered, np.where(np.arange(len(ordered)) % 2 == 0, 1, -1)


def apply_spread_spectrum_watermark(image_source, pixels, *, key, strength=1):
    """Return a new image with keyed +/-strength changes at supplied pixels.

    pixels is an iterable such as {(10, 20), (30, 40)}. Only blue changes;
    alpha is preserved, including at transparent pixels. Values are clipped
    to 0..255. Fully clipped patterns raise ValueError instead of succeeding
    without changing anything. More coordinates provide more evidence.
    """
    image = _load(image_source)
    coordinates, signs = _parameters(image, pixels, key, strength)
    array = np.array(image)
    xs, ys = np.array(coordinates).T
    original = array[ys, xs, 2].astype(np.int16)
    marked = np.clip(original + strength * signs, 0, 255).astype(np.uint8)
    if np.array_equal(original, marked):
        raise ValueError('all selected modifications were clipped; choose other pixels')
    array[ys, xs, 2] = marked
    return Image.fromarray(array)


def detect_spread_spectrum_watermark(image_source, original_source, pixels, *, key, strength=1):
    """Compare the residual against the expected keyed additive pattern.

    Requires the original source and identical coordinates/key/strength.
    correlation and agreement are scores, not confidence probabilities.
    Thresholds are engineering defaults, not calibrated false-positive rates.
    A single/few-pixel match is weak evidence; use many dispersed coordinates.
    """
    original = _load(original_source)
    image = _load(image_source)
    if image.size != original.size:
        raise ValueError('image dimensions must match the original')
    coordinates, signs = _parameters(original, pixels, key, strength)
    xs, ys = np.array(coordinates).T
    clean = np.array(original)[ys, xs, 2].astype(float)
    suspect = np.array(image)[ys, xs, 2].astype(float)
    expected = np.clip(clean + strength * signs, 0, 255) - clean
    usable = expected != 0
    count = int(np.count_nonzero(usable))
    if not count:
        return {'detected': False, 'correlation': 0.0, 'agreement': 0.0, 'samples': 0}
    expected = expected[usable]
    residual = (suspect - clean)[usable]
    denominator = float(np.linalg.norm(expected) * np.linalg.norm(residual))
    correlation = float(np.dot(expected, residual) / denominator) if denominator else 0.0
    agreement = float(np.mean(residual == expected))
    return {'detected': correlation >= 0.8 and agreement >= 0.95,
            'correlation': correlation, 'agreement': agreement, 'samples': count}
