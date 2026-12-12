"""Independent blind image signatures: Fibonacci red + Haar wavelet blue.

These are engineering presence checks, not proof of provenance. PNG is preferred.
Neither layer stores the separate survey API's payload.
"""
from dataclasses import asdict
import os

from fibPixelsWatermark import embed_watermark, detect_watermark
from wavelet_watermark import _load, apply_wavelet_watermark, detect_wavelet_watermark


def _key(key):
    # A public default supports the service's existing fixed-marker workflow.
    # Configure the same private key on encoder and detector for keyed use.
    return key if key is not None else os.environ.get(
        "WATERMARK_FIB_KEY", "aimark-fibonacci-layer-v1")


def apply_layered_watermark(width, height, image_source, *, key=None, step=8):
    """Overlay two signatures on the same image using independent RGB channels.

    Requires both dimensions >=16. Preserves dimensions/alpha, leaves input
    unchanged, and refuses success unless BOTH detectors match the final image.
    """
    image = _load(width, height, image_source)
    fib = embed_watermark(image, _key(key), step, channel=0)
    result = apply_wavelet_watermark(width, height, fib)
    if not detect_layered_watermark(width, height, result, key=key, step=step)["both_detected"]:
        raise ValueError("combined watermark verification failed")
    return result


def detect_layered_watermark(width, height, image_source, *, key=None, step=8):
    """Report both blind checks; detected means either surviving signature.

    Smaller legacy wavelet images remain detectable, but cannot be double-marked.
    Agreement is a match score, not a calibrated probability.
    """
    image = _load(width, height, image_source)
    if (width // 2) * (height // 2) >= 64:
        wavelet = detect_wavelet_watermark(width, height, image)
    else:
        wavelet = {"detected": False, "agreement": 0.0}
    if width >= 16 and height >= 16:
        fib = asdict(detect_watermark(image, _key(key), step, channel=0))
    else:
        fib = {"detected": False, "agreement": 0.0, "pairs": 0,
               "false_positive_bound": 1.0}
    return {"detected": wavelet["detected"] or fib["detected"],
            "both_detected": wavelet["detected"] and fib["detected"],
            "wavelet": wavelet, "fibonacci": fib}
