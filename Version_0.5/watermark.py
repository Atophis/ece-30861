"""Basic content watermarks for one image, audio clip, or video at a time.

Images receive a Haar wavelet watermark. Video receives a Haar mark in each
frame, a Fibonacci pixel mark in the first frame, and an ultrasonic mark in
its first audio track when the track is at least 1.28 seconds long.

Install requirements.txt, then use watermark_bytes(data, filename) from Flask,
or run: python watermark.py input.mp3 output.mp3

has_watermark(data, filename) verifies the mark from decoded media, not metadata.
Audio is resampled to 48 kHz for processing. MP3 uses floating-point PCM to
preserve decoded peaks. Audio/video are re-encoded in the original format.
PNG/JPEG inputs are treated as still images.
"""

import argparse
from collections import Counter
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
import subprocess
import tempfile

import imageio_ffmpeg
import numpy as np
import soundfile as sf
from PIL import Image, ImageOps

from fibPixelsWatermark import detect_fib_plane, embed_fib_plane
from wavelet_watermark import (
    apply_wavelet_watermark,
    detect_wavelet_plane,
    detect_wavelet_watermark,
    embed_wavelet_plane,
    wavelet_locations,
)


IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg"})
AUDIO_EXTENSIONS = frozenset({".m4a", ".mp3", ".wav"})
VIDEO_EXTENSIONS = frozenset({
    ".mp4", ".avi", ".mov", ".mpg", ".mpeg", ".mpeg2", ".mpeg-2", ".m2v",
})
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | AUDIO_EXTENSIONS | VIDEO_EXTENSIONS

# Fixed 64-bit identifier shared by the visual and audio marks.
_MARKER_BITS = np.unpackbits(
    np.frombuffer(bytes.fromhex("a6d35c9e71b48f02"), dtype=np.uint8)
).reshape(8, 8)
_SAMPLE_RATE = 48000
_SYMBOL_SAMPLES = 960  # 20 ms per bit, 1.28 seconds for all 64 bits.
_ORIGINAL_AUDIO_FREQUENCIES = (1200, 2200)
_PREVIOUS_AUDIO_PAIRS = ((600, 900), (1050, 1450), (1500, 1850))
_ULTRASONIC_AUDIO_PAIRS = ((22_000, 22_800), (21_100, 21_950), (21_700, 22_200))
_MP3_RETRY_AUDIO_PAIRS = ((21_300, 21_900),)
_ULTRASONIC_CUTOFF_HZ = 23_500
_QUIET_AUDIO_MIN_RMS = 0.025
_QUIET_AUDIO_MIN_ACTIVE_SYMBOLS = 60
_AUDIO_SCAN_SYMBOLS = 256
_QUIET_AUDIO_MAX_PEAK = 0.025
_QUIET_AUDIO_RMS_FRACTION = 0.06
_MP3_AUDIO_RMS_FRACTION = 0.12
_MP3_RECOVERY_MAX_PEAK = 0.045
_QUIET_AUDIO_MIN_MATCHES = 56
_QUIET_AUDIO_DETECTION_FLOOR = 0.0009
_VIDEO_AUDIO_MIN_PEAK = 0.002
_VIDEO_WAVELET_STEP = 40.0
ProgressCallback = Callable[[int, str], None]


class WatermarkError(ValueError):
    """The input cannot be watermarked or its format is unsupported."""


def _report_progress(progress: ProgressCallback | None, percent: int, message: str) -> None:
    if progress is not None:
        progress(percent, message)


def _ffmpeg_command(args):
    return [
        imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner",
        "-loglevel", "error", "-y", *map(str, args),
    ]


def _run_ffmpeg(args: list[str]) -> bytes:
    try:
        result = subprocess.run(
            _ffmpeg_command(args),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=False,
        )
    except (OSError, RuntimeError) as exc:
        raise WatermarkError("FFmpeg is unavailable; install requirements.txt.") from exc
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise WatermarkError(f"Cannot process this media file: {detail[-1500:]}")
    return result.stdout


def _suffix(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise WatermarkError("Unsupported file type.")
    return suffix


def _audio_basis(frequencies: tuple[int, ...]) -> np.ndarray:
    time = np.arange(_SYMBOL_SAMPLES) / _SAMPLE_RATE
    phase = 2 * np.pi * np.asarray(frequencies)[:, None] * time
    return np.stack((np.sin(phase), np.cos(phase)), axis=1)


def _audio_weights(blocks: np.ndarray, basis: np.ndarray) -> np.ndarray:
    components = basis.reshape(-1, _SYMBOL_SAMPLES)
    weights = (blocks @ components.T) * (2 / _SYMBOL_SAMPLES)
    return weights.reshape(len(blocks), len(basis), 2)


def _audio_pair_basis(pairs: tuple[tuple[int, int], ...]) -> np.ndarray:
    return _audio_basis(tuple(frequency for pair in pairs for frequency in pair))


def _select_audio_window(samples: np.ndarray) -> tuple[int, np.ndarray]:
    symbols = _MARKER_BITS.size
    complete_blocks = len(samples) // _SYMBOL_SAMPLES
    if complete_blocks < symbols:
        raise WatermarkError("The audio watermark needs at least 1.28 seconds of audio.")

    blocks = samples[:complete_blocks * _SYMBOL_SAMPLES].reshape(
        complete_blocks, _SYMBOL_SAMPLES, -1
    )
    rms = np.empty(complete_blocks)
    for first in range(0, complete_blocks, _AUDIO_SCAN_SYMBOLS):
        batch = blocks[first:first + _AUDIO_SCAN_SYMBOLS]
        # Measure the audio per channel so DC and stereo cancellation do not
        # inflate or hide the level of the source.
        rms[first:first + len(batch)] = np.sqrt(np.var(batch, axis=1).mean(axis=1))

    active = rms >= _QUIET_AUDIO_MIN_RMS
    window = np.ones(symbols, dtype=np.int8)
    count = np.convolve(active.astype(np.int8), window, mode="valid")
    masked_rms = np.where(active, rms, 0)
    total = np.convolve(masked_rms, window, mode="valid")
    eligible = count >= _QUIET_AUDIO_MIN_ACTIVE_SYMBOLS
    if not np.any(eligible):
        raise WatermarkError("The audio has no 1.28-second passage with enough sound to mask the watermark.")
    start = int(np.argmax(np.where(eligible, total, -np.inf)))

    return start * _SYMBOL_SAMPLES, masked_rms[start:start + symbols]


def _mix_quiet_audio_marker(
    samples: np.ndarray,
    levels: np.ndarray,
    pairs: tuple[tuple[int, int], ...],
    peak_limit: float,
    sample_bounds: tuple[float, float],
) -> None:
    bits = _MARKER_BITS.ravel()
    symbols = np.arange(bits.size)
    blocks = samples.reshape(bits.size, _SYMBOL_SAMPLES, -1)
    basis = _audio_pair_basis(pairs)
    weights = _audio_weights(blocks.mean(axis=2), basis).reshape(bits.size, -1, 2, 2)
    peaks = np.linalg.norm(weights, axis=-1)
    chosen = peaks[symbols, :, bits]
    other = peaks[symbols, :, 1 - bits]

    # Choose the pair that requires the smallest correction in active blocks.
    target = levels[:, None]
    boost = np.maximum(target - chosen, 0)
    suppress = np.maximum(other - 0.2 * np.maximum(target, chosen), 0)
    active = levels > 0
    pair = np.argmin(np.sum(np.square(boost[active]) + np.square(suppress[active]), axis=0))

    # Reinforce the chosen carrier at its existing phase. Reserve as much
    # correction for suppressing the other carrier, within the global cap.
    pair_weights = weights[:, pair]
    pair_peaks = peaks[:, pair, :, None]
    phases = np.zeros_like(pair_weights)
    phases[:, :, 0] = 1
    np.divide(pair_weights, pair_peaks, out=phases, where=pair_peaks > 0)
    boost = boost[:, pair]
    correction_limit = np.minimum(2 * levels, peak_limit)
    suppress = np.minimum(suppress[:, pair], correction_limit - boost)
    phases[symbols, bits] *= boost[:, None]
    phases[symbols, 1 - bits] *= -suppress[:, None]
    pair_basis = basis[2 * pair:2 * pair + 2].reshape(4, _SYMBOL_SAMPLES)
    correction = phases.reshape(bits.size, 4) @ pair_basis

    # Taper the tone transitions over 3 ms without fading the source audio.
    fade = np.ones(_SYMBOL_SAMPLES)
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 144))
    fade[:len(ramp)], fade[-len(ramp):] = ramp, ramp[::-1]
    correction *= fade

    # Limit a whole symbol together. Clipping individual samples would create
    # lower-frequency distortion from the ultrasonic carriers.
    minimum, maximum = sample_bounds
    headroom = np.where(
        correction >= 0, maximum - blocks.max(axis=2), blocks.min(axis=2) - minimum
    )
    magnitude = np.abs(correction)
    gain = np.ones_like(correction)
    np.divide(headroom, magnitude, out=gain, where=magnitude > headroom)
    blocks += (correction * gain.min(axis=1, keepdims=True))[..., None]


def _decode_audio(source: Path, target: Path) -> None:
    pcm_codec = "pcm_f32le" if source.suffix.lower() == ".mp3" else "pcm_s16le"
    _run_ffmpeg(["-i", str(source), "-map", "0:a:0", "-vn",
                 "-ar", str(_SAMPLE_RATE), "-c:a", pcm_codec, str(target)])


def _read_pcm(path: Path) -> tuple[np.ndarray, int]:
    samples, _ = sf.read(str(path), dtype="float64", always_2d=True)
    return samples, samples.shape[1]


def _watermark_audio(source: Path, target: Path, suffix: str, progress=None) -> None:
    decoded = target.with_name("decoded.wav")
    _report_progress(progress, 10, "Decoding the audio")
    _decode_audio(source, decoded)
    samples, _ = _read_pcm(decoded)
    if not len(samples):
        raise WatermarkError("The audio contains no samples.")
    mp3 = suffix == ".mp3"
    rms_fraction = _MP3_AUDIO_RMS_FRACTION if mp3 else _QUIET_AUDIO_RMS_FRACTION
    sample_bounds = (-1.0, 1.0 - 1 / 32768)
    attempts = [(_ULTRASONIC_AUDIO_PAIRS, _QUIET_AUDIO_MAX_PEAK)]
    if mp3:
        # MP3 decoding can legitimately produce samples above full scale.
        # Keep those peaks and the source gain, and limit only the marker.
        source_peak = max(1.0, float(samples.max()), -float(samples.min()))
        sample_bounds = (-source_peak, source_peak)
        attempts.extend((
            (_MP3_RETRY_AUDIO_PAIRS, _QUIET_AUDIO_MAX_PEAK),
            (_ULTRASONIC_AUDIO_PAIRS[:1], _MP3_RECOVERY_MAX_PEAK),
        ))

    start, rms = _select_audio_window(samples)
    _report_progress(progress, 35, "Applying the audio watermark")

    cutoff = str(_ULTRASONIC_CUTOFF_HZ)
    codecs = {
        ".m4a": ["-c:a", "aac", "-b:a", "192k", "-cutoff", cutoff, "-f", "ipod"],
        ".mp3": ["-c:a", "libmp3lame", "-sample_fmt", "fltp",
                 "-q:a", "0", "-cutoff", cutoff, "-f", "mp3"],
        ".wav": ["-c:a", "pcm_s16le", "-f", "wav"],
    }
    marked = target.with_name("marked.wav")
    for index, (pairs, limit) in enumerate(attempts):
        # Build each candidate from the original PCM, including after a failed encode.
        subtype = "FLOAT" if mp3 else "PCM_16"
        _write_marked_pcm(marked, samples, start, rms, rms_fraction, pairs, limit,
                          sample_bounds, subtype)

        _run_ffmpeg(["-i", str(marked), "-map", "0:a:0", *codecs[suffix], str(target)])
        _report_progress(progress, 60 + 10 * index, "Checking the encoded audio")
        if _audio_has_watermark(target, allow_original=False):
            return

    raise WatermarkError(
        "The ultrasonic watermark could not be verified in the encoded audio. "
        "Try a 48 kHz PCM WAV copy of the original or a recording with more headroom."
    )


def _write_marked_pcm(path, samples, start, rms, fraction, pairs, limit, bounds, subtype):
    stop = start + rms.size * _SYMBOL_SAMPLES
    passage = samples[start:stop].copy()
    levels = np.minimum(rms * fraction, limit)
    _mix_quiet_audio_marker(passage, levels, pairs, limit, bounds)
    with sf.SoundFile(str(path), "w", samplerate=_SAMPLE_RATE,
                      channels=samples.shape[1], subtype=subtype) as audio:
        for section in (samples[:start], passage, samples[stop:]):
            audio.write(section)


def _has_original_audio_marker(blocks: np.ndarray, bits: np.ndarray) -> bool:
    symbols = np.arange(bits.size)
    weights = _audio_weights(blocks[:bits.size], _audio_basis(_ORIGINAL_AUDIO_FREQUENCIES))
    peaks = np.linalg.norm(weights, axis=-1)
    chosen = peaks[symbols, bits]
    other = peaks[symbols, 1 - bits]
    return bool(np.all(chosen > 2 * other) and np.all(chosen > 2 / _SYMBOL_SAMPLES))


def _audio_has_watermark(source: Path, *, allow_original: bool = True) -> bool:
    decoded = source.with_name("detect.wav")
    _decode_audio(source, decoded)
    pairs = _ULTRASONIC_AUDIO_PAIRS + _MP3_RETRY_AUDIO_PAIRS
    if allow_original:
        pairs += _PREVIOUS_AUDIO_PAIRS
    basis = _audio_pair_basis(pairs)
    bits = _MARKER_BITS.ravel().astype(np.int8)
    tail = np.empty((0, len(pairs), 2), dtype=np.int8)
    with sf.SoundFile(str(decoded)) as audio:
        if audio.frames < bits.size * _SYMBOL_SAMPLES:
            return False
        read_size = _AUDIO_SCAN_SYMBOLS * _SYMBOL_SAMPLES
        for samples in audio.blocks(blocksize=read_size, dtype="float64", always_2d=True):
            complete = len(samples) // _SYMBOL_SAMPLES
            if not complete:
                break
            blocks = samples[:complete * _SYMBOL_SAMPLES].reshape(complete, _SYMBOL_SAMPLES, -1)
            mono = blocks.mean(axis=2)
            if allow_original and not len(tail) and _has_original_audio_marker(mono, bits):
                return True
            weights = _audio_weights(mono, basis).reshape(complete, -1, 2, 2)
            peaks = np.linalg.norm(weights, axis=-1)
            matches = (peaks > 2 * peaks[..., ::-1]) & (peaks > _QUIET_AUDIO_DETECTION_FLOOR)
            evidence = np.concatenate((tail, matches.astype(np.int8)))
            for pair in range(len(pairs)):
                zeros, ones = evidence[:, pair].T
                scores = np.correlate(zeros, 1 - bits, mode="valid")
                scores += np.correlate(ones, bits, mode="valid")
                if np.any(scores >= _QUIET_AUDIO_MIN_MATCHES):
                    return True

            # Keep enough evidence to test windows crossing the next read boundary.
            tail = evidence[1 - bits.size:]
    return False


def watermark_bytes(
    data: bytes, filename: str, *, progress: ProgressCallback | None = None,
) -> bytes:
    """Return marked media bytes, keeping the filename's format.

    Images require at least 64 2-by-2 blocks. Standalone audio needs a usable
    1.28-second passage. The optional progress callback receives processing
    milestones as a percentage and a short description.
    The caller's data and original file are never modified.
    """
    suffix = _suffix(filename)
    if not data:
        raise WatermarkError("The uploaded file is empty.")
    try:
        if suffix in IMAGE_EXTENSIONS:
            return _watermark_image(data, suffix, progress)
        with tempfile.TemporaryDirectory(prefix="watermark-") as directory:
            source = Path(directory) / ("input" + suffix)
            target = Path(directory) / ("output" + suffix)
            source.write_bytes(data)
            if suffix in AUDIO_EXTENSIONS:
                _watermark_audio(source, target, suffix, progress)
            else:
                _watermark_video(source, target, suffix, progress)
            return target.read_bytes()
    except (OSError, ValueError, sf.SoundFileError) as exc:
        if isinstance(exc, WatermarkError):
            raise
        raise WatermarkError("The uploaded file is invalid or could not be processed.") from exc


def has_watermark(data: bytes, filename: str) -> bool:
    """Detect this module's fixed marker in decoded content; no original needed.

    Cropping, trimming, or other edits can remove this basic watermark.
    Invalid/unsupported files raise WatermarkError rather than report a match.
    """
    suffix = _suffix(filename)
    try:
        if suffix in IMAGE_EXTENSIONS:
            return _image_has_wavelet_watermark(data, suffix)
        with tempfile.TemporaryDirectory(prefix="watermark-check-") as directory:
            source = Path(directory) / ("input" + suffix)
            source.write_bytes(data)
            if suffix in AUDIO_EXTENSIONS:
                return _audio_has_watermark(source)
            return _video_has_watermark(source)
    except (OSError, ValueError, sf.SoundFileError) as exc:
        if isinstance(exc, WatermarkError):
            raise
        raise WatermarkError("The file is invalid or could not be decoded.") from exc


def watermark_file(input_path: str | Path, output_path: str | Path) -> Path:
    """Save a marked copy, refusing to replace the input or an existing output."""
    source, target = Path(input_path), Path(output_path)
    suffix = _suffix(str(source))
    output_suffix = _suffix(str(target))
    jpeg_alias = {suffix, output_suffix} <= {".jpg", ".jpeg"}
    if suffix != output_suffix and not jpeg_alias:
        raise WatermarkError("Input and output must use the same file extension.")
    if source.resolve() == target.resolve():
        raise WatermarkError("Choose a different output path to keep the original.")
    marked = watermark_bytes(source.read_bytes(), source.name)
    with target.open("xb") as output:
        output.write(marked)
    return target


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Input media file")
    parser.add_argument("output", help="New watermarked file with the same extension")
    args = parser.parse_args()
    try:
        result = watermark_file(args.input, args.output)
    except (WatermarkError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Watermarked file saved to {result}")


def _watermark_image(data: bytes, suffix: str, progress=None) -> bytes:
    """Apply the Haar watermark and verify it survives output encoding."""
    expected_format = "PNG" if suffix.lower() == ".png" else "JPEG"
    try:
        _report_progress(progress, 10, "Reading the image")
        with Image.open(BytesIO(data)) as source:
            if source.format != expected_format:
                raise WatermarkError("The image contents do not match its extension.")
            oriented = ImageOps.exif_transpose(source)
            has_alpha = "A" in oriented.getbands() or "transparency" in oriented.info
            mode = "RGBA" if expected_format == "PNG" and has_alpha else "RGB"
            image = oriented.convert(mode)
            _report_progress(progress, 35, "Applying the image watermark")
            image = apply_wavelet_watermark(image.width, image.height, image)
            output = BytesIO()
            options = {"quality": 100, "subsampling": 0} if expected_format == "JPEG" else {}
            image.save(output, format=expected_format, **options)
            result = output.getvalue()
            _report_progress(progress, 80, "Checking the encoded image")
            if not _image_has_wavelet_watermark(result, suffix):
                raise WatermarkError(
                    "Image encoding damaged the wavelet watermark. Use PNG input for lossless output."
                )
            return result
    except ValueError as exc:
        if isinstance(exc, WatermarkError):
            raise
        raise WatermarkError(str(exc)) from exc
    except OSError as exc:
        raise WatermarkError("Unable to read or watermark the image.") from exc


def _image_has_wavelet_watermark(data: bytes, suffix: str) -> bool:
    """Detect Haar marks in images; retain legacy marker checks for video."""
    expected_format = "PNG" if suffix.lower() == ".png" else "JPEG"
    try:
        with Image.open(BytesIO(data)) as source:
            if source.format != expected_format:
                raise WatermarkError("The image contents do not match its extension.")
            image = ImageOps.exif_transpose(source)
            image.load()
            # A valid image below embedding capacity has no wavelet signature.
            try:
                return detect_wavelet_watermark(image.width, image.height, image)["detected"]
            except ValueError as exc:
                if "2-by-2 blocks" in str(exc):
                    return False
                raise
    except (OSError, ValueError) as exc:
        if isinstance(exc, WatermarkError):
            raise
        raise WatermarkError("The file is invalid or could not be decoded.") from exc


def _image_has_watermark(data: bytes) -> bool:
    """Detect the marker from pixels, allowing minor compression damage."""
    try:
        with Image.open(BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).convert("L")
            for cell in range(1, 5):
                side = 8 * cell
                if image.width < side or image.height < side:
                    continue
                pixels = np.asarray(image.crop((0, 0, side, side)), dtype=np.float32)
                cells = pixels.reshape(8, cell, 8, cell).mean(axis=(1, 3))
                matches = np.count_nonzero((cells >= 128) == _MARKER_BITS)
                contrast = cells[_MARKER_BITS == 1].mean() - cells[_MARKER_BITS == 0].mean()
                if matches >= 62 and contrast >= 100:
                    return True
    except (OSError, ValueError) as exc:
        raise WatermarkError("The file is invalid or could not be decoded.") from exc
    return False


def _first_video_frame(source: Path) -> bytes:
    """Decode the first video stream to PNG, including display rotation."""
    return _run_ffmpeg([
        "-i", str(source), "-map", "0:v:0", "-frames:v", "1",
        "-c:v", "png", "-f", "image2pipe", "pipe:1",
    ])


def _watermark_video(source: Path, target: Path, suffix: str, progress=None) -> None:
    """Stream marked luma frames through FFmpeg and mux the first audio track."""
    _report_progress(progress, 10, "Reading the video timeline")
    mpeg = suffix not in {".mp4", ".mov", ".avi"}
    # Perform the MPEG frame-rate conversion before applying the one-frame mark.
    rate_filter = "fps=25," if mpeg else ""
    has_audio, time_base, frame_times, last_duration = _video_timeline(source, rate_filter)
    timing = target.with_name("video-timing.txt")
    timing.write_text(_video_timing_filter(time_base, frame_times), encoding="ascii")
    args = ["-f", "yuv4mpegpipe", "-i", "pipe:0"]
    if has_audio and suffix != ".m2v":
        _report_progress(progress, 20, "Processing the video audio track")
    audio = _prepare_video_audio(source, suffix) if has_audio and suffix != ".m2v" else None
    if suffix != ".m2v":
        args += ["-i", audio or source]
    args += ["-map", "0:v:0"]
    if suffix != ".m2v":
        args += ["-map", "1:a:0?"]
    args += ["-/filter:v", timing]
    if suffix in {".mp4", ".mov"}:
        muxer = "mp4" if suffix == ".mp4" else "mov"
        args += [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
            "-fps_mode:v", "passthrough", "-enc_time_base:v", "filter",
            "-movflags", "+faststart", "-f", muxer,
        ]
        if last_duration > 0:
            # MP4/MOV derives sample durations from DTS deltas and needs the
            # final duration to keep the last presentation frame in its edit list.
            args += ["-bsf:v", f"setts=pts=PTS:dts=DTS:duration={last_duration}"]
        args += ["-c:a", "copy"] if audio else ["-c:a", "aac", "-b:a", "192k"]
    elif suffix == ".avi":
        args += ["-c:v", "mpeg4", "-q:v", "2", "-fps_mode:v", "passthrough",
                 "-enc_time_base:v", "filter", "-f", "avi"]
        args += ["-c:a", "pcm_s16le"] if audio else ["-c:a", "libmp3lame", "-q:a", "2"]
    else:
        args += ["-c:v", "mpeg2video", "-q:v", "2", "-fps_mode:v", "passthrough"]
        if suffix == ".m2v":
            args += ["-an", "-f", "mpeg2video"]
        else:
            # MP2 discards the ultrasonic tones. Use program-stream LPCM.
            args += ["-c:a", "pcm_s16be"] if audio else ["-c:a", "mp2", "-b:a", "192k"]
            args += ["-f", "mpeg"]
    _report_progress(progress, 30, "Watermarking video frames")
    _write_video_frames(source, target, args, len(frame_times), rate_filter, progress)
    _report_progress(progress, 94, "Checking the encoded video")
    if not _video_has_layers(target):
        raise WatermarkError("The image watermarks could not be verified in the encoded video.")
    if audio and not _audio_has_watermark(target, allow_original=False):
        raise WatermarkError("The audio watermark could not be verified in the encoded video.")


def _video_timeline(source, rate_filter=""):
    # A raw frame pipe carries pixels and frame rate, but not individual PTS.
    # Read source timestamps at minimal resolution before starting the pipe.
    index = _run_ffmpeg([
        "-i", source, "-map", "0:v:0", "-map", "0:a:0?", "-c:a", "copy",
        "-vf", f"{rate_filter}scale=2:2:flags=fast_bilinear", "-c:v", "rawvideo",
        "-fps_mode:v", "passthrough", "-enc_time_base:v", "filter",
        "-f", "framecrc", "pipe:1",
    ]).decode("ascii").splitlines()
    time_bases = [line.split()[-1] for line in index if line.startswith("#tb 0:")]
    timing = [line.split(",")[2:4] for line in index if line.startswith("0,")]
    if not time_bases or not timing:
        raise WatermarkError("Cannot read the video timeline.")
    times = [int(timestamp) for timestamp, _ in timing]
    return "#media_type 1: audio" in index, time_bases[0], times, int(timing[-1][1])


def _video_timing_filter(time_base, times):
    # Encode constant-rate portions of the source timeline as a linear term.
    # A balanced expression handles variable-rate portions without a long
    # chain of comparisons for each frame.
    intervals = Counter(end - start for start, end in zip(times, times[1:]))
    interval = intervals.most_common(1)[0][0] if intervals else 0
    offsets = [(0, times[0])]
    for frame, timestamp in enumerate(times[1:], start=1):
        offset = timestamp - frame * interval
        if offset != offsets[-1][1]:
            offsets.append((frame, offset))

    def offset_expression(first, last):
        if first == last:
            return str(offsets[first][1])
        middle = (first + last + 1) // 2
        earlier = offset_expression(first, middle - 1)
        later = offset_expression(middle, last)
        return f"if(lt(N,{offsets[middle][0]}),{earlier},{later})"

    offset = offset_expression(0, len(offsets) - 1)
    return f"settb={time_base},setpts='{interval}*N+({offset})'"


def _prepare_video_audio(source: Path, suffix: str) -> Path | None:
    decoded = source.with_name("video-decoded.wav")
    _run_ffmpeg([
        "-i", source, "-map", "0:a:0", "-vn",
        # Keep any delay before the first audio sample when remuxing.
        "-af", f"aresample={_SAMPLE_RATE}:async=1:first_pts=0",
        "-c:a", "pcm_s16le", decoded,
    ])
    samples, _ = _read_pcm(decoded)
    if len(samples) < _MARKER_BITS.size * _SYMBOL_SAMPLES:
        return None

    attempts = (
        (_QUIET_AUDIO_RMS_FRACTION, _ULTRASONIC_AUDIO_PAIRS, _QUIET_AUDIO_MAX_PEAK),
        (_MP3_AUDIO_RMS_FRACTION, _ULTRASONIC_AUDIO_PAIRS, _QUIET_AUDIO_MAX_PEAK),
        (_MP3_AUDIO_RMS_FRACTION, _ULTRASONIC_AUDIO_PAIRS[:1], _MP3_RECOVERY_MAX_PEAK),
    )
    try:
        start, rms = _select_audio_window(samples)
    except WatermarkError:
        # Use a low fixed ultrasonic level when the video has a quiet track.
        start = 0
        rms = np.full(_MARKER_BITS.size, _VIDEO_AUDIO_MIN_PEAK)
        attempts = ((1.0, _ULTRASONIC_AUDIO_PAIRS, _VIDEO_AUDIO_MIN_PEAK),)

    wav = source.with_name("video-marked.wav")
    aac = suffix in {".mp4", ".mov"}
    marked = source.with_name("video-marked.m4a") if aac else wav
    bounds = (-1.0, 1.0 - 1 / 32768)
    for fraction, pairs, limit in attempts:
        _write_marked_pcm(wav, samples, start, rms, fraction, pairs, limit, bounds, "PCM_16")
        if aac:
            _run_ffmpeg([
                "-i", wav, "-c:a", "aac", "-b:a", "192k",
                "-cutoff", str(_ULTRASONIC_CUTOFF_HZ), marked,
            ])
        if _audio_has_watermark(marked, allow_original=False):
            return marked
    raise WatermarkError("The audio watermark could not be verified in the video soundtrack.")


def _y4m_dimensions(header):
    if not header.startswith(b"YUV4MPEG2 "):
        raise WatermarkError("Cannot read video frames.")
    fields = {tag[:1]: tag[1:] for tag in header.split()[1:]}
    return int(fields[b"W"]), int(fields[b"H"])


def _fib_reserved(width, height):
    ys, xs = wavelet_locations(width, height)
    return {(int(x) + dx, int(y) + dy) for y, x in zip(ys, xs)
            for dy in (0, 1) for dx in (0, 1)}


def _write_video_frames(source, target, output_args, expected_frames, rate_filter, progress=None):
    # Keep chroma planes intact. Pad only for even 4:2:0 dimensions and enough
    # room for both signatures. The frame pipe bounds memory to a few frames.
    width = "max(16,ceil(iw/2)*2)"
    height = f"max(max(16,ceil(ih/2)*2),ceil(256/({width}))*2)"
    filters = f"{rate_filter}pad=w='{width}':h='{height}'"
    decode_args = [
        "-i", source, "-map", "0:v:0", "-vf", filters,
        "-fps_mode", "passthrough", "-pix_fmt", "yuv420p", "-f", "yuv4mpegpipe", "pipe:1",
    ]
    try:
        decode_cmd = _ffmpeg_command(decode_args)
        encode_cmd = _ffmpeg_command([*output_args, target])
    except (OSError, RuntimeError) as exc:
        raise WatermarkError("FFmpeg is unavailable; install requirements.txt.") from exc

    with tempfile.TemporaryFile() as errors, subprocess.Popen(
        decode_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
    ) as decoder, subprocess.Popen(
        encode_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errors,
    ) as encoder:
        try:
            header = decoder.stdout.readline()
            width, height = _y4m_dimensions(header)
            reserved = _fib_reserved(width, height)
            luma_size = width * height
            size = luma_size * 3 // 2
            encoder.stdin.write(header)
            frame_count = 0
            reported = 30
            while frame_header := decoder.stdout.readline():
                raw = bytearray(decoder.stdout.read(size))
                if not frame_header.startswith(b"FRAME") or len(raw) != size:
                    raise WatermarkError("Cannot read a complete video frame.")
                plane = np.frombuffer(raw, dtype=np.uint8, count=luma_size).reshape(height, width)
                embed_wavelet_plane(plane, step=_VIDEO_WAVELET_STEP)
                if frame_count == 0:
                    embed_fib_plane(plane, reserved)
                encoder.stdin.write(frame_header)
                encoder.stdin.write(raw)
                frame_count += 1
                if progress is not None:
                    percent = 30 + 60 * min(frame_count, expected_frames) // expected_frames
                    if percent > reported:
                        progress(percent, "Watermarking video frames")
                        reported = percent

            encoder.stdin.close()
            decode_status = decoder.wait()
            encode_status = encoder.wait()
            if decode_status or encode_status or frame_count != expected_frames:
                raise WatermarkError("Cannot encode the watermarked video.")
        except (OSError, WatermarkError) as exc:
            errors.seek(0)
            detail = errors.read().decode("utf-8", errors="replace").strip()
            if detail:
                raise WatermarkError(f"Cannot process this video: {detail[-1500:]}") from exc
            raise
        finally:
            for process in (decoder, encoder):
                if process.poll() is None:
                    process.kill()


def _video_has_layers(source: Path) -> bool:
    decoded = BytesIO(_run_ffmpeg([
        "-i", source, "-map", "0:v:0", "-frames:v", "1",
        "-pix_fmt", "yuv420p", "-f", "yuv4mpegpipe", "pipe:1",
    ]))
    width, height = _y4m_dimensions(decoded.readline())
    luma_size = width * height
    if not decoded.readline().startswith(b"FRAME"):
        raise WatermarkError("Cannot read the first video frame.")
    if width < 16 or height < 16 or luma_size < 512:
        return False  # Older videos can be below the capacity of the two layers.
    plane = np.frombuffer(decoded.read(luma_size), dtype=np.uint8).reshape(height, width)
    return (detect_wavelet_plane(plane, step=_VIDEO_WAVELET_STEP)["detected"]
            and detect_fib_plane(plane, _fib_reserved(width, height)))


def _video_has_watermark(source: Path) -> bool:
    """Detect the luma signatures or the older grid marker."""
    return _video_has_layers(source) or _image_has_watermark(_first_video_frame(source))


if __name__ == "__main__":
    _main()

