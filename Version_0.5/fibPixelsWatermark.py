"""Fibonacci pixel-pair watermark for the full-resolution video luma plane."""

from bisect import bisect
from collections.abc import Iterable
from functools import cache
import hashlib
from itertools import accumulate
import math
import os
import random

import numpy as np

_MIN_PIXELS = 256
_MAX_PIXELS = 8192
_STEP = 48
_THRESHOLD = 0.90
_REFERENCE_SIZE = (600, 300)


def _spiral_arcs(width, height):
    """Yield the centers, radii and orientations of the Fibonacci arcs."""
    span_x, span_y = 2, 1
    sizes = [0, 1, 1]
    while span_x <= width or span_y <= height:
        side = sizes[-1] + sizes[-2]
        sizes.append(side)
        if span_x == side:
            span_y += side
        else:
            span_x += side

    sizes = sizes[2:]
    center_x = sum(sizes[2::4])
    center_y = sum(sizes[1::4])
    yield center_x, center_y, 0, 0
    previous = 1
    for index, side in enumerate(sizes):
        turn = index % 4
        change = side - previous
        dx, dy = ((1, -change), (-change, -1), (-1, change), (change, 1))[turn]
        center_x += dx
        center_y += dy
        yield center_x, center_y, side - 1, turn
        previous = side


def _arc_pixels(center_x, center_y, radius, turn):
    """Rasterize one quarter-circle with integer midpoint steps."""
    x, y = radius, 0
    error = 1 - radius
    while x >= y:
        for dx, dy in ((x, y), (y, x)):
            px, py = ((dy, dx), (dx, -dy), (-dy, -dx), (-dx, dy))[turn]
            yield center_x + px, center_y + py
        y += 1
        if error < 0:
            error += 2 * y + 1
        else:
            x -= 1
            error += 2 * (y - x) + 1


@cache
def _scatter_template():
    width, height = _REFERENCE_SIZE
    arcs = tuple(_spiral_arcs(width, height))
    centers = []
    for cx, cy, radius, turn in arcs:
        for x, y in dict.fromkeys(_arc_pixels(cx, cy, radius, turn)):
            if 0 <= x < width and 0 <= y < height:
                centers.append((x, y, max(1, radius)))
    # Favor the outer bands without letting the largest turn dominate.
    outer_radius = arcs[-2][2]
    weights = list(accumulate(min(1.0, (radius / outer_radius) ** 3) for _, _, radius in centers))
    eye = [center for center in centers if center[2] <= height // 5]
    return centers, weights, eye


def findFinalPixels(
    width: int, height: int, reserved: Iterable[tuple[int, int]] = (),
) -> set[tuple[int, int]]:
    """Pick reproducible scattered (x, y) sites across the full frame."""
    if type(width) is not int or type(height) is not int or min(width, height) < 1:
        raise ValueError("Frame dimensions must be positive integers.")
    reserved = {(x, y) for x, y in reserved if 0 <= x < width and 0 <= y < height}
    capacity = width * height - len(reserved)
    count = min(capacity, _MAX_PIXELS, max(_MIN_PIXELS, width * height // 20))
    count -= count % 2  # The encoder uses disjoint pairs.
    centers, weights, eye = _scatter_template()
    scale_x = width / _REFERENCE_SIZE[0]
    scale_y = height / _REFERENCE_SIZE[1]
    rng = random.Random(0)
    selected = set()
    for _ in range(8 * count):
        if rng.random() < 0.01:
            cx, cy, radius = rng.choice(eye)
        else:
            index = bisect(weights, rng.random() * weights[-1], hi=len(weights) - 1)
            cx, cy, radius = centers[index]
        angle = math.tau * rng.random()
        # Sample the old scatter falloff (1 - distance² / radius²)² directly.
        distance = 0.70 * radius * math.sqrt(1.0 - rng.random() ** (1.0 / 3.0))
        x = math.floor((cx + distance * math.cos(angle)) * scale_x)
        y = math.floor((cy + distance * math.sin(angle)) * scale_y)
        if 0 <= x < width and 0 <= y < height and (x, y) not in reserved:
            selected.add((x, y))
            if len(selected) == count:
                return selected

    # At the minimum video size, reserved Haar pixels may leave just enough
    # usable sites. Fill only to the minimum needed to read the signature.
    minimum = min(capacity, _MIN_PIXELS)
    for index in range(width * height):
        if len(selected) >= minimum:
            break
        point = (index % width, index // width)
        if point not in reserved:
            selected.add(point)
    return selected


def _legacy_final_pixels(width, height, reserved):
    """Select the narrow spiral used by previously watermarked videos."""
    selected = set()
    reserved = set(reserved)
    for arc in _spiral_arcs(width, height):
        for x, y in _arc_pixels(*arc):
            if not (0 <= x < width and 0 <= y < height):
                continue
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                point = (x + dx, y + dy)
                if 0 <= point[0] < width and 0 <= point[1] < height and point not in reserved:
                    selected.add(point)
            if len(selected) >= _MAX_PIXELS:
                return selected

    # Refill small or heavily reserved frames to keep enough pairs for detection.
    for index in range(width * height):
        if len(selected) >= _MIN_PIXELS:
            break
        point = (index % width, index // width)
        if point not in reserved:
            selected.add(point)
    return selected


def _pattern(plane, reserved, *, legacy=False):
    if plane.ndim != 2 or plane.dtype != np.uint8:
        raise ValueError("FibPixels requires a two-dimensional uint8 luma plane.")
    height, width = plane.shape
    select_pixels = _legacy_final_pixels if legacy else findFinalPixels
    coords = sorted(select_pixels(width, height, reserved), key=lambda point: (point[1], point[0]))
    if len(coords) < _MIN_PIXELS:
        return []

    key = os.environ.get("WATERMARK_FIB_KEY", "aimark-fibonacci-layer-v1")
    if not key:
        raise ValueError("WATERMARK_FIB_KEY must be nonempty.")
    size = (width, height)
    seed = hashlib.sha256(b"fib-watermark-v1:" + key.encode("utf-8") + str(size).encode("ascii"))
    rng = random.Random(int.from_bytes(seed.digest(), "big"))
    rng.shuffle(coords)
    pair_count = len(coords) // 2
    chips = [1] * (pair_count // 2) + [-1] * (pair_count - pair_count // 2)
    rng.shuffle(chips)
    return list(zip(coords[0::2], coords[1::2], chips))


def embed_fib_plane(plane: np.ndarray, reserved: Iterable[tuple[int, int]] = ()) -> None:
    """Mark the plane in place, excluding reserved (x, y) coordinates."""
    pairs = _pattern(plane, reserved)
    if not pairs:
        raise ValueError("A video frame needs 256 unreserved pixels for FibPixels.")

    period = 4 * _STEP
    for (ax, ay), (bx, by), chip in pairs:
        first, second = int(plane[ay, ax]), int(plane[by, bx])
        difference = first - second
        offset = chip * _STEP
        nearest = round((difference - offset) / period)
        candidates = (offset + period * index for index in (nearest - 1, nearest, nearest + 1))
        target = min(
            (candidate for candidate in candidates if -255 <= candidate <= 255),
            key=lambda candidate: abs(candidate - difference),
        )
        # Preserve the pair mean where clipping allows it.
        value = round((first + second + target) / 2)
        value = min(min(255, 255 + target), max(max(0, target), value))
        plane[ay, ax], plane[by, bx] = value, value - target


def detect_fib_plane(plane: np.ndarray, reserved: Iterable[tuple[int, int]] = ()) -> bool:
    """Check the scattered FibPixels signature or the original narrow one."""
    reserved = tuple(reserved)
    return (_matches_signature(plane, _pattern(plane, reserved))
            or _matches_signature(plane, _pattern(plane, reserved, legacy=True)))


def _matches_signature(plane, pairs):
    if not pairs:
        return False

    matches = 0
    period = 4 * _STEP
    for (ax, ay), (bx, by), chip in pairs:
        phase = (int(plane[ay, ax]) - int(plane[by, bx])) % period
        positive_distance = abs(phase - _STEP)
        negative_distance = abs(phase - 3 * _STEP)
        decoded = 1 if positive_distance < negative_distance else -1
        if positive_distance != negative_distance and decoded == chip:
            matches += 1
    return matches / len(pairs) >= _THRESHOLD
