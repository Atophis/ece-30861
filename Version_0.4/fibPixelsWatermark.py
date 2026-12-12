import hashlib
import io
import math
import random
from dataclasses import dataclass

from PIL import Image

def addPoint(dx, dy, toggle):
    if toggle == 1:
        px, py = dx, -dy

    elif toggle == 2:
        px, py = -dy, -dx

    elif toggle == 3:
        px, py = -dx, dy

    else:
        px, py = dy, dx

    return px, py

def findCurvePixels(cx, cy, radius, toggle):
    if not isinstance(radius, int) or radius < 0:
        raise ValueError("radius must be a nonnegative integer")

    # points = set()
    points = []
    x, y = radius, 0
    error = 1 - radius

    while (x >= y):
        px, py = addPoint(x, y, toggle)
        points.append((cx + px, cy + py))

        px, py = addPoint(y, x, toggle)
        points.append((cx + px, cy + py))

        y += 1
        if (error < 0):
            error += 2 * y + 1
        else:
            x -= 1
            error += 2 * (y - x) + 1

    # return sorted(points)
    return points

def scatter_pixels(pixel, radius, concentration=0.5, seed=None):
    """
    pixel: Center coordinate as (x, y).
    radius: Positive integer distance in pixels.
    concentration: Selection probability near the center, from 0 to 1.
    seed: Optional value for repeatable results.
    """
    if not isinstance(radius, int) or radius <= 0:
        raise ValueError("radius must be a positive integer")
    if not 0 <= concentration <= 1:
        raise ValueError("concentration must be between 0 and 1")

    cx, cy = pixel
    if not isinstance(cx, int) or not isinstance(cy, int):
        raise ValueError("pixel coordinates must be integers")

    rng = random.Random(seed)
    scattered = set()
    radius_squared = radius * radius

    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            distance_squared = dx * dx + dy * dy

            if distance_squared >= radius_squared:
                continue

            # Highest probability at the center; approaches zero at the edge.
            probability = concentration * (
                1 - distance_squared / radius_squared
            ) ** 2

            if rng.random() < probability:
                scattered.add((cx + dx, cy + dy))

    return scattered

def calcFib(w, h):
    currWidth = 2
    currHeight = 1
    fibValues = [0, 1, 1]

    # calculate fibonacci sequence values that will fit within
    # the width and height values provided
    while (currWidth <= w or currHeight <= h): # changing or to and makes sure the center is always inside the range of the page, but it cannot handle long images
        fn = fibValues[-1] + fibValues[-2]
        fibValues.append(fn)
