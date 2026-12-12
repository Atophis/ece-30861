import random
from PIL import Image
import math
import hashlib
import io
from dataclasses import dataclass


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

    while x >= y:
        px, py = addPoint(x, y, toggle)
        points.append((cx + px, cy + py))

        px, py = addPoint(y, x, toggle)
        points.append((cx + px, cy + py))

        y += 1
        if error < 0:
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
            probability = concentration * (1 - distance_squared / radius_squared) ** 2

            if rng.random() < probability:
                scattered.add((cx + dx, cy + dy))

    return scattered


def calcFib(w, h):
    currWidth = 2
    currHeight = 1
    fibValues = [0, 1, 1]

    # calculate fibonacci sequence values that will fit within
    # the width and height values provided
    while (
        currWidth <= w or currHeight <= h
    ):  # changing or to and makes sure the center is always inside the range of the page, but it cannot handle long images
        fn = fibValues[-1] + fibValues[-2]
        fibValues.append(fn)
        if currWidth == fn:
            currHeight += fn
        else:
            if currHeight == fn:
                currWidth += fn

    # removing this code segment allows the spiral to continue to the edge of the page
    # remove overflowing pixel size values from calcFib result
    # if (len(fibValues) > 0):
    #     if (currWidth > currHeight and currWidth > w):
    #         currWidth = currWidth - fibValues[-1]
    #     else:
    #         if (currHeight > currWidth and currHeight > h):
    #             currHeight = currHeight - fibValues[-1]
    #     fibValues.pop(-1)

    # else:
    #     raise ValueError("error 201: fatal error occured - index by -1 failed")

    return fibValues, currWidth, currHeight


def calcPixels(w, h):
    # 0 = right, 1 = top, 2 = left, 3 = bottom
    toggle = 0

    # calculate fibonacci and remove first numbers
    fib, centerOrigin = calcCenter(w, h)
    fib.pop(0)
    fib.pop(0)

    # set starting pixel
    # pixels will have [center x, center y, radius, toggle]
    pixelList = []
    center = [centerOrigin[0], centerOrigin[1], 0, 0]
    pixelList.append(center)

    for i in range(len(fib)):
        if i - 1 == -1:
            prevBoxInc = 1
        else:
            prevBoxInc = fib[i - 1]
        boxInc = fib[i]
        lastPixelX = pixelList[-1][0]
        lastPixelY = pixelList[-1][1]

        # increase right
        if toggle == 0:
            # newPixel = [(lastPixelX + boxInc), (lastPixelY + boxInc - 1), boxInc - 1, toggle]
            newPixel = [
                (lastPixelX + 1),
                (lastPixelY - (boxInc - prevBoxInc)),
                boxInc - 1,
                toggle,
            ]
            toggle += 1

        # increase top
        elif toggle == 1:
            newPixel = [
                (lastPixelX - (boxInc - prevBoxInc)),
                (lastPixelY - 1),
                boxInc - 1,
                toggle,
            ]
            toggle += 1

        # increase left
        elif toggle == 2:
            newPixel = [
                (lastPixelX - 1),
                (lastPixelY + (boxInc - prevBoxInc)),
                boxInc - 1,
                toggle,
            ]
            toggle += 1

        # increase bottom
        elif toggle == 3:
            newPixel = [
                (lastPixelX + (boxInc - prevBoxInc)),
                (lastPixelY + 1),
                boxInc - 1,
                toggle,
            ]
            toggle = 0

        else:
            raise ValueError("error 101: fatal error encountered.")

        pixelList.append(newPixel)

    return (pixelList, fib)


def calcCenter(w, h):
    # calculate size values for fibonacci
    fib, maxWidth, maxHeight = calcFib(w, h)

    # calcualte center based off fibonacci sizing
    centerX = 0
    centerY = 0
    center = [0, 0]
    toggle = 0  # 0 = right, 1 = top, 2 = left, 3 = bottom

    for i in range(2, len(fib)):
        value = fib[i]

        # increase right
        if toggle == 0:
            toggle += 1

        # increase top (changes orgin location)
        elif toggle == 1:
            centerY += value
            toggle += 1

        # increase left (changes orgin location)
        elif toggle == 2:
            centerX += value
            toggle += 1

        # increase bottom
        elif toggle == 3:
            toggle = 0

        else:
            raise ValueError("error 102: fatal error encountered.")

    center[0] = centerX
    center[1] = centerY

    return fib, center


def findFullPixels(w, h):
    # points = set()
    points = []
    pixelsCalc, fib = calcPixels(w, h)
    for value in pixelsCalc:
        pixels = findCurvePixels(value[0], value[1], value[2], value[3])
        points.extend(pixels)

    # remove duplicate pixels
    pointsCleaned = list(dict.fromkeys(points))

    return pointsCleaned, fib


def findFinalPixels(width, height):
    """Deterministic, bounded Fibonacci selection; at least 256 unique pixels.

    O(width*height + max(width,height)) time, O(width*height) space.
    Fixed local neighborhoods replace the growing-radius scattering loops.
    Coordinates outside the image are discarded before indexing.
    """
    if not isinstance(width, int) or not isinstance(height, int):
        raise ValueError("dimensions must be integers")
    if width < 16 or height < 16:
        raise ValueError("minimum image dimensions are 16x16")
    points, _ = findFullPixels(width, height)
    selected = set()
    for x, y in points:
        if 0 <= x < width and 0 <= y < height:
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                if 0 <= x + dx < width and 0 <= y + dy < height:
                    selected.add((x + dx, y + dy))
            if len(selected) >= 8192:
                break
    # Small images need enough chips for a useful statistical decision.
    required = max(256, len(selected))
    for y in range(height):
        for x in range(width):
            if len(selected) >= required:
                return selected
            selected.add((x, y))
    return selected


# Blind spread-spectrum/QIM hybrid. A fixed signature is spread over keyed
# pixel pairs; quantization suppresses host-image interference at each chip.
# This detects presence, rather than storing a user-defined message.


@dataclass(frozen=True)
class DetectionResult:
    detected: bool
    agreement: float
    pairs: int
    false_positive_bound: float


def _pattern(size, key):
    if not isinstance(key, (str, bytes)) or not key:
        raise ValueError("a nonempty secret key is required")
    key = key.encode("utf-8") if isinstance(key, str) else key
    # Canonical order is required: never rely on set iteration order.
    coords = sorted(findFinalPixels(*size), key=lambda p: (p[1], p[0]))
    seed = hashlib.sha256(
        b"fib-watermark-v1:" + key + str(size).encode("ascii")
    ).digest()
    rng = random.Random(int.from_bytes(seed, "big"))
    rng.shuffle(coords)
    n = len(coords) // 2
    # Balanced signature reduces sensitivity to image-wide biases.
    chips = [1] * (n // 2) + [-1] * (n - n // 2)
    rng.shuffle(chips)
    return [(coords[2 * i], coords[2 * i + 1], chips[i]) for i in range(n)]


def _working_image(image):
    if image.mode not in ("L", "RGB", "RGBA"):
        return image.convert("RGBA" if "transparency" in image.info else "RGB")
    return image.copy()


def _read_channel(pixels, pos, mode, channel=2):
    value = pixels[pos]
    return value if mode == "L" else value[channel]


def _write_channel(pixels, pos, mode, value, channel=2):
    if mode == "L":
        pixels[pos] = value
    else:
        old = pixels[pos]
        pixels[pos] = old[:channel] + (value,) + old[channel + 1 :]


def _validate_step(step):
    if type(step) is not int or not 2 <= step <= 64:
        raise ValueError("step must be an integer from 2 to 64")


def embed_watermark(image, key, step=8, *, channel=2):
    """Return a watermarked copy. Save as PNG; retain key and step.

    Each +/-1 chip selects a difference lattice: chip*step + 4*step*k.
    The nearest feasible lattice point minimizes the pair's modification.
    Only grayscale or the chosen RGB channel changes; alpha is preserved.
    channel defaults to blue (2); the layered workflow uses red (0).
    """
    _validate_step(step)
    if type(channel) is not int or channel not in (0, 1, 2):
        raise ValueError("channel must be 0 (red), 1 (green), or 2 (blue)")
    out = _working_image(image)
    pattern = _pattern(out.size, key)
    pixels = out.load()
    for a, b, chip in pattern:
        va = _read_channel(pixels, a, out.mode, channel)
        vb = _read_channel(pixels, b, out.mode, channel)
        period = 4 * step
        k = round((va - vb - chip * step) / period)
        candidates = (chip * step + period * j for j in (k - 1, k, k + 1))
        target = min(
            (d for d in candidates if -255 <= d <= 255),
            key=lambda d: abs(d - (va - vb)),
        )
        # Preserve the pair mean where possible, with safe endpoint handling.
        new_a = round((va + vb + target) / 2)
        new_a = min(min(255, 255 + target), max(max(0, target), new_a))
        _write_channel(pixels, a, out.mode, new_a, channel)
        _write_channel(pixels, b, out.mode, new_a - target, channel)
    return out


def detect_watermark(image, key, step=8, threshold=0.90, *, channel=2):
    """Blind presence detection: no original image is required.

    The bound is a conservative ideal independent random-chip model estimate,
    not a calibrated guarantee for arbitrary/adversarial images or key searches.
    Dimensions, key, step and pixel alignment must match embedding.
    """
    _validate_step(step)
    if type(channel) is not int or channel not in (0, 1, 2):
        raise ValueError("channel must be 0 (red), 1 (green), or 2 (blue)")
    if not 0.5 < threshold <= 1:
        raise ValueError("threshold must be greater than 0.5 and at most 1")
    work = _working_image(image)
    pattern = _pattern(work.size, key)
    pixels = work.load()
    matches = 0
    for a, b, chip in pattern:
        diff = _read_channel(pixels, a, work.mode, channel) - _read_channel(
            pixels, b, work.mode, channel
        )
        phase = diff % (4 * step)
        positive_distance = abs(phase - step)
        negative_distance = abs(phase - 3 * step)
        # Equal distances are ambiguous, and never counted as evidence.
        decoded = 1 if positive_distance < negative_distance else -1
        matches += positive_distance != negative_distance and decoded == chip
    agreement = matches / len(pattern)
    bound = math.exp(-2 * len(pattern) * max(0, agreement - 0.5) ** 2)
    return DetectionResult(agreement >= threshold, agreement, len(pattern), bound)


def applyWatermark(data: bytes, suffix: str = ".png", *, key, step=8) -> bytes:
    """Bytes interface; lossless PNG output only to preserve the signature."""
    if suffix.lower() != ".png":
        raise ValueError("use .png output; JPEG is not supported reliably")
    with Image.open(io.BytesIO(data)) as image:
        marked = embed_watermark(image, key, step)
        buffer = io.BytesIO()
        marked.save(buffer, format="PNG")
        return buffer.getvalue()


if __name__ == "__main__":
    import argparse
    import json
    from dataclasses import asdict

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("embed", "detect"))
    parser.add_argument("input")
    parser.add_argument("--output", help="PNG destination for embed")
    parser.add_argument("--key", required=True)
    parser.add_argument("--step", type=int, default=8)
    args = parser.parse_args()
    with Image.open(args.input) as image:
        if args.action == "embed":
            if not args.output or not args.output.lower().endswith(".png"):
                parser.error("embed requires --output ending in .png")
            embed_watermark(image, args.key, args.step).save(args.output, "PNG")
        else:
            print(
                json.dumps(
                    asdict(detect_watermark(image, args.key, args.step)), indent=2
                )
            )
