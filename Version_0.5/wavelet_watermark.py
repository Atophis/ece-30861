"""Standalone blind Haar-detail watermark; lossless PNG output is recommended.

This fixed signature is independent of the existing survey/API watermark.
It is not a proof of ownership and is not designed to survive resizing/JPEG.
"""
from io import BytesIO

import numpy as np
from PIL import Image

_SIGNATURE = np.unpackbits(np.frombuffer(bytes.fromhex('a6d35c9e71b48f02'), dtype=np.uint8))
_REPEATS = 1
_STEP = 8.0
_MIN_MARGIN = 3.0  # Coefficient units; maximum possible margin is _STEP / 2.
_BITS = np.tile(_SIGNATURE, _REPEATS)
_ROW_OFFSETS = np.array([0, 0, 1, 1])
_COLUMN_OFFSETS = np.array([0, 1, 0, 1])
_DETAIL_SIGNS = np.array([1, 1, -1, -1])
_CANDIDATES = np.array([
    (index, scale, offset)
    for index in range(-4, 5)
    for scale in (1.0, 1.5, 2.0)
    for offset in (0, -0.25, 0.25)
])


def _load(width, height, source):
    """Accept a Pillow image, path, encoded bytes, or readable binary stream."""
    if any(type(value) is not int or value <= 0 for value in (width, height)):
        raise ValueError('width and height must be positive integers')
    if isinstance(source, Image.Image):
        image = source.copy()
    else:
        if isinstance(source, (bytes, bytearray)):
            source = BytesIO(source)
        with Image.open(source) as opened:
            opened.load()
            image = opened.copy()
    if image.size != (width, height):
        raise ValueError('width and height must match the source image; no resizing is performed')
    return image.convert('RGBA' if 'A' in image.getbands() or 'transparency' in image.info else 'RGB')


def wavelet_locations(width, height):
    """Return arrays of the selected blocks' top-left rows and columns."""
    columns = width // 2
    available = columns * (height // 2)
    count = len(_BITS)
    if available < count:
        raise ValueError(f'image needs at least {count} 2-by-2 blocks')
    indexes = np.linspace(0, available - 1, count, dtype=int)
    rows, columns = np.divmod(indexes, columns)
    return 2 * rows, 2 * columns


def _locations(array):
    return list(zip(*wavelet_locations(array.shape[1], array.shape[0])))


def _detail(block):
    # Orthonormal 2-D Haar vertical-detail coefficient of the blue channel.
    a, b, c, d = block.astype(float).ravel()
    return (a + b - c - d) / 2


def _block_pixels(plane):
    rows, columns = wavelet_locations(plane.shape[1], plane.shape[0])
    return rows[:, None] + _ROW_OFFSETS, columns[:, None] + _COLUMN_OFFSETS


def embed_wavelet_plane(plane, *, step=_STEP):
    """Embed the fixed signature in a writable uint8 pixel plane in place."""
    rows, columns = _block_pixels(plane)
    blocks = plane[rows, columns].astype(float)
    coefficients = (blocks @ _DETAIL_SIGNS) / 2

    # Try the nearby quantization bins, including extra displacement to
    # compensate for clipping on saturated pixels.
    offsets, scales, fractions = _CANDIDATES.T
    indexes = np.rint(coefficients / step)[:, None] + offsets
    changes = scales * ((indexes + fractions) * step - coefficients[:, None]) / 2
    reconstructed = np.clip(
        np.rint(blocks[:, None, :] + changes[..., None] * _DETAIL_SIGNS), 0, 255
    )

    # Evaluate after rounding and clipping. Among valid candidates, choose the
    # lowest squared pixel change, breaking ties by the original search order.
    actual = (reconstructed @ _DETAIL_SIGNS) / 2
    decoded = np.rint(actual / step)
    margins = step / 2 - np.abs(actual - decoded * step)
    valid = (indexes % 2 == _BITS[:, None]) & (decoded % 2 == _BITS[:, None])
    valid &= margins >= _MIN_MARGIN * (step / _STEP)
    if not np.all(valid.any(axis=1)):
        raise ValueError('image cannot meet the minimum wavelet coefficient margin')
    costs = np.square(reconstructed - blocks[:, None, :]).sum(axis=-1)
    best = np.argmin(np.where(valid, costs, np.inf), axis=1)
    plane[rows, columns] = reconstructed[np.arange(len(blocks)), best]


def detect_wavelet_plane(plane, *, step=_STEP):
    """Check a pixel plane for the fixed signature at the given step."""
    blocks = plane[_block_pixels(plane)].astype(float)
    coefficients = (blocks @ _DETAIL_SIGNS) / 2
    bits = np.rint(coefficients / step).astype(int) % 2
    votes = bits.reshape(_REPEATS, len(_SIGNATURE)).sum(axis=0)
    recovered = votes > _REPEATS // 2
    agreement = float(np.mean(recovered == _SIGNATURE))
    return {'detected': agreement >= 0.95, 'agreement': agreement}


def apply_wavelet_watermark(width, height, image_source):
    """Return a new Pillow image with a fixed 64-bit Haar-detail watermark.

    Stores one signature bit per block in 64 selected blue-channel 2x2 blocks,
    including fully/partially transparent pixels; dimensions and alpha are preserved.
    Raises ValueError if clipping prevents reliable embedding. The input is
    unchanged. Save the returned image as PNG to preserve the coefficient bits.
    """
    array = np.array(_load(width, height, image_source))
    embed_wavelet_plane(array[:, :, 2])
    if not detect_wavelet_plane(array[:, :, 2])['detected']:
        raise ValueError('watermark verification failed')
    return Image.fromarray(array)


def detect_wavelet_watermark(width, height, image_source):
    """Blind signature check; agreement is a bit-match score, not a probability.

    Requires the same dimensions and alignment. The 95% threshold is an
    engineering default, not a calibrated false-positive or security guarantee.
    """
    return detect_wavelet_plane(np.asarray(_load(width, height, image_source))[:, :, 2])
