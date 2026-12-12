"""Black-box tests for the optional text payload and five media formats in the pod API."""

from contextlib import contextmanager
from functools import partial
from io import BytesIO
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4
import wave

import imageio_ffmpeg
from PIL import Image

from .checks import (
    TargetJobError, check_health, check_job_schema, check_missing_job, expect_json, expect_project_error,
    expect_status, image_file, job_link, require,
)
from .client import CommunicationError, TargetError
from .shared_cases import build_shared_cases


def wav_sample():
    output = BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "uncompressed"))
        audio.writeframes(b"\0\0" * 4000)
    return output.getvalue()


def fixture(fmt):
    if fmt in ("PNG", "JPEG"):
        return image_file(fmt)
    if fmt == "WAV":
        return "sample.wav", wav_sample(), "audio/wav"
    if fmt == "MP3":
        command = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-f", "wav", "-i", "pipe:0",
                   "-f", "mp3", "pipe:1"]
        result = subprocess.run(command, input=wav_sample(), capture_output=True, check=True, timeout=5)
        return "sample.mp3", result.stdout, "audio/mpeg"
    path = Path(__file__).resolve().parents[1] / "testing" / "fixtures" / "crescent-moon.mp4"
    return "sample.mp4", path.read_bytes(), "video/mp4"


def validate_result(fmt, filename, data):
    if fmt in ("JPEG", "PNG"):
        try:
            with Image.open(BytesIO(data)) as image:
                require(image.format == fmt, f"Downloaded image was {image.format}; expected {fmt}.")
                image.load()
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise AssertionError(f"Downloaded media is not a decodable {fmt} image.") from exc
        return
    # Select the demuxer explicitly to detect a target returning another container.
    demuxer = {"WAV": "wav", "MP3": "mp3", "MP4": "mov"}[fmt]
    stream = "0:v:0" if fmt == "MP4" else "0:a:0"
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / filename
        path.write_bytes(data)
        command = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-xerror", "-protocol_whitelist", "file",
                   "-f", demuxer, "-i", str(path), "-map", stream, "-t", "0.15", "-f", "null", "-"]
        try:
            result = subprocess.run(command, capture_output=True, timeout=5)
        except subprocess.TimeoutExpired as exc:
            raise AssertionError(f"The downloaded {fmt} did not decode within five seconds.") from exc
        require(result.returncode == 0, f"The downloaded {fmt} could not be decoded.")


def _read_detection(client, media):
    result = expect_json(client.request("POST", "/detect", file=media), 200, "Detect")
    require(type(result.get("detected")) is bool, "Detection must return a boolean detected field.")
    require(result.get("mediaKind") == media[2].split("/")[0], "Detection returned the wrong mediaKind.")
    confidence = result.get("confidence")
    require(type(confidence) in (float, int) and 0 <= confidence <= 1,
            "Detection confidence must be a number between zero and one.")
    return result


def check_detection(client, media, marked, payload):
    result = _read_detection(client, media)
    require(result["detected"] is marked, f"Expected detected={marked} for {media[0]}.")
    require(result.get("payload") == payload, "Detection returned an unexpected payload.")


def submit(client, media, payload):
    fields = [("payload", payload)] if payload is not None else []
    response = client.request("POST", "/watermark-jobs", fields=fields, file=media)
    job = expect_json(response, 202, "Create job")
    check_job_schema(job, "Create job", media[2].split("/")[0])
    path = job_link(client, response.headers.get("Location"), "/watermark-jobs/" + job["id"], "Create job")
    return job["id"], path


def download(client, media, job_id, path, *, accepted_mime_types=None):
    while True:
        job = expect_json(client.request("GET", path), 200, "Poll job")
        check_job_schema(job, "Poll job", media[2].split("/")[0])
        require(job["id"] == job_id, "Job ID changed during polling.")
        if job["status"] == "completed":
            break
        client.pause(0.1)
    result_path = job_link(client, job["resultUrl"], path + "/result", "Poll job")
    response = client.request("GET", result_path)
    expect_status(response, 200, "Download result")
    mime = response.headers.get("Content-Type", "").partition(";")[0].strip().lower()
    allowed_mimes = (media[2],) if accepted_mime_types is None else accepted_mime_types
    require(mime in allowed_mimes,
            f"Downloaded Content-Type was {mime}; expected {' or '.join(allowed_mimes)}.")
    return media[0], response.body, media[2]


def roundtrip(client, fmt, payload):
    media = fixture(fmt)
    check_detection(client, media, False, None)
    marked = download(client, media, *submit(client, media, payload))
    validate_result(fmt, marked[0], marked[1])
    check_detection(client, marked, True, payload)
    return f"Clean {fmt} tested negative. Its marked download decoded as {fmt} and tested positive."


def isolated_jobs(client):
    media = image_file("PNG")
    first = submit(client, media, "first job")
    second = submit(client, media, "second job")
    require(first[0] != second[0], "Separate submissions returned the same job ID.")
    check_detection(client, download(client, media, *second), True, "second job")
    check_detection(client, download(client, media, *first), True, "first job")
    return "Two jobs on the same image retained their own IDs and payloads."


def malformed(client):
    for route in ("/watermark-jobs", "/detect"):
        expect_project_error(client.request("POST", route), 400, f"{route} without a file")
    response = client.request("POST", "/watermark-jobs", fields=[("payload", "x" * 65)], file=image_file("PNG"))
    expect_project_error(response, 400, "65-character payload")
    return "Missing files and a 65-character payload returned HTTP 400 with project errors."


def unsupported(client):
    for route in ("/watermark-jobs", "/detect"):
        expect_project_error(client.request("POST", route, file=image_file("GIF")), 415, f"{route} with GIF")
    return "Both upload routes rejected GIF with HTTP 415 and a project error."


_SUFFIX_FORMATS = {
    ".png": "PNG", ".jpeg": "JPEG", ".wav": "WAV", ".mp4": "MP4", ".mp3": "MP3", ".jpg": "JPEG",
}


def _file_type_samples():
    # Verify the actual bytes independently of the target and the names used below.
    samples = {fmt: fixture(fmt) for fmt in dict.fromkeys(_SUFFIX_FORMATS.values())}
    for fmt, (name, data, _) in samples.items():
        validate_result(fmt, name, data)

    # Keep the PNG MIME here to catch targets that ignore the filename entirely.
    # The multi-extension rows below also test PNG bytes declared as image/jpeg.
    _, png, png_mime = samples["PNG"]
    converted = BytesIO()
    with Image.open(BytesIO(png)) as image:
        image.convert("RGB").save(converted, format="JPEG")
    jpeg = converted.getvalue()
    validate_result("JPEG", "sample.jpeg", jpeg)
    yield "PNG", ("sample.jpeg", png, png_mime)
    yield "JPEG", ("sample.jpeg", jpeg, "image/jpeg")

    # Give each final suffix the same name and declared MIME for every input.
    # Only the bytes change, so checking the name against the HTTP header cannot pass.
    for suffix, expected in _SUFFIX_FORMATS.items():
        prefix = "".join(ext for ext, fmt in _SUFFIX_FORMATS.items() if fmt != expected and ext != ".jpg")
        name = "a" + prefix + suffix
        for actual, (_, data, _) in samples.items():
            yield actual, (name, data, samples[expected][2])


def _check_file_type(client, route, media, matches):
    if not matches:
        response = client.request("POST", route, file=media)
        require(response.status_code in (400, 415),
                f"Expected HTTP 400 or 415, received HTTP {response.status_code}.")
        expect_project_error(response, response.status_code, "Reject mismatched file")
        return response.status_code
    if route == "/detect":
        check_detection(client, media, False, None)
        return 200
    # A successful submission must also finish, even for a multi-extension name.
    download(client, media, *submit(client, media, None))
    return 202


def file_type_mismatch(client):
    """Compare independently decoded content with the final suffix on both upload routes."""
    line = "{:<7} {:<23} {:<9} {:<7} {:<7} {}"
    rows = []
    problems = []
    error = None
    for actual, media in _file_type_samples():
        name = media[0]
        matches = actual == _SUFFIX_FORMATS[Path(name).suffix.lower()]
        expected = "accept" if matches else "reject"
        cells = []
        for route in ("/watermark-jobs", "/detect"):
            try:
                cells.append(str(_check_file_type(client, route, media, matches)))
            except (AssertionError, TargetError, TargetJobError, CommunicationError) as exc:
                # Keep checking the other route and formats even after a bad response.
                if not isinstance(exc, AssertionError):
                    error = error or exc
                cells.append("FAIL" if isinstance(exc, AssertionError) else "ERROR")
                problems.append(f"{actual} as {name} on {route} - {exc}")
        result = "ERROR" if "ERROR" in cells else "FAIL" if "FAIL" in cells else "PASS"
        rows.append(line.format(actual, name, expected, *cells, result))
    summary = f"{len(rows)} uploads checked on both routes, {len(problems)} unexpected responses."
    note = "The two sample.jpeg rows use the original PNG and its JPEG conversion."
    header = line.format("Content", "Upload name", "Expected", "Insert", "Detect", "Result")
    message = "\n".join([summary, note, header, "-" * len(header), *rows, *problems])
    if error is not None:
        raise type(error)(message) from error
    require(not problems, message)
    return message


def _convert_image(media, fmt, quality=90):
    """Re-encode pixels without copying watermark tags or calling the embedding API."""
    output = BytesIO()
    with Image.open(BytesIO(media[1])) as source:
        options = {"quality": quality} if fmt == "JPEG" else {}
        source.convert("RGB").save(output, format=fmt, **options)
    name = "persistence." + fmt.lower()
    data = output.getvalue()
    validate_result(fmt, name, data)
    return name, data, "image/" + fmt.lower()


def watermark_persistence(client):
    """Test two known marks. Record every loss before failing this diagnostic."""
    # Use a detailed image so the four JPEG quality settings exercise real compression.
    photo = Path(__file__).resolve().parents[1] / "testing" / "fixtures" / "earthrise.jpg"
    with Image.open(photo) as image:
        image.thumbnail((512, 512))
        raw = BytesIO()
        image.convert("RGB").save(raw, format="PNG")
    clean_png = ("persistence.png", raw.getvalue(), "image/png")
    clean_jpeg = _convert_image(clean_png, "JPEG", quality=90)
    png_payload = "png-" + uuid4().hex
    jpeg_payload = "jpeg-" + uuid4().hex
    line = "{:<7} {:<6} {:<3} {:<26} {:<8} {:<6} {:<10} {}"
    header = line.format("ID", "Result", "Src", "Operation", "Detected", "Conf.", "Payload", "Finding")
    rows = []
    failures = []
    first_losses = []
    payloads = {"P": png_payload, "J": jpeg_payload, "-": None}

    def report(interruption=None):
        summary = f"Diagnostic only. {len(failures)}/{len(rows)} checks failed."
        if interruption:
            summary += f" Incomplete run. {interruption}"
        return "\n".join([
            summary, f"P = marked PNG, payload {png_payload}", f"J = marked JPEG, payload {jpeg_payload}",
            "R = rename. C = conversion round and leg. Round 1 starts at WP-04 (P) and WP-07 (J).",
            "First loss on each affected path - " + (", ".join(first_losses) or "none"),
            header, "-" * len(header), *rows,
        ])

    @contextmanager
    def operation(label):
        # Preserve earlier measurements if a later job, response or connection fails.
        try:
            yield
        except (AssertionError, TargetError, TargetJobError, CommunicationError) as exc:
            raise type(exc)(report(f"{label} - {exc}")) from exc

    def mark(media, fmt, payload):
        with operation(f"Prepare marked {fmt}"):
            marked = download(client, media, *submit(client, media, payload))
            validate_result(fmt, *marked[:2])
            return marked

    def record(key, passed, *columns):
        rows.append(line.format(key, "PASS" if passed else "FAIL", *columns))
        if not passed:
            failures.append(key)

    def observe(key, label, media, src, prior_loss=None, *, baseline=False):
        """Return the first missing or incorrect mark in this particular chain."""
        with operation(f"{key} {label}"):
            try:
                result = _read_detection(client, media)
            except AssertionError as exc:
                record(key, False, src, label, "-", "-", "-", str(exc))
                return prior_loss or "unverified"
        detected, recovered = result["detected"], result.get("payload")
        expected = payloads[src]
        exact = detected == (expected is not None) and recovered == expected
        comparison = "none" if recovered is None else "exact" if recovered == expected else "different"
        if expected is None:
            note = "clean" if exact else "false positive" if detected else "unexpected payload"
        elif baseline:
            note = "verified" if exact else "source unverified"
        elif prior_loss == "unverified":
            note = "verified now" if exact else "prior check unverified"
        elif exact:
            note = "recovered" if prior_loss else "retained"
        elif detected:
            note = "payload mismatch"
        elif prior_loss:
            note = f"absent after {prior_loss}"
        else:
            note = "lost here"
            first_losses.append(key)
        record(key, exact, src, label, str(detected), f"{result['confidence']:.3f}", comparison, note)
        if baseline and not exact:
            return "unverified"
        return None if exact else prior_loss or key

    observe("WP-01", "Clean PNG", clean_png, "-")
    marked_png = mark(clean_png, "PNG", png_payload)
    png_base = observe("WP-02", "Marked PNG", marked_png, "P", baseline=True)
    # Each quality starts from the same verified PNG, never a previous JPEG.
    by_quality = {}
    for number, quality in enumerate((100, 90, 75, 50), start=3):
        converted = _convert_image(marked_png, "JPEG", quality)
        loss = observe(f"WP-{number:02}", f"PNG -> JPEG Q{quality}", converted, "P", png_base)
        by_quality[quality] = converted, loss

    # WP-07 needs its own marked JPEG, independent of any loss in WP-03 through WP-06.
    marked_jpeg = mark(clean_jpeg, "JPEG", jpeg_payload)
    jpeg_base = observe("SRC-J", "Marked JPEG", marked_jpeg, "J", baseline=True)
    j_png = _convert_image(marked_jpeg, "PNG")
    j_loss = observe("WP-07", "JPEG -> PNG", j_png, "J", jpeg_base)
    p_jpeg, p_loss = by_quality[90]
    p_png = _convert_image(p_jpeg, "PNG")
    p_loss = observe("WP-08", "PNG -> JPEG Q90 -> PNG", p_png, "P", p_loss)
    observe("WP-09", "Clean PNG -> JPEG Q90", clean_jpeg, "-")

    # Keep each rename byte-for-byte identical. A rejected wrong suffix says
    # nothing about persistence, so restore the suffix and detect again.
    for src, original, base, names in (
        ("P", marked_png, png_base, ("copy.png", "copy.jpeg.png", "wrong.jpeg", "restored.PNG")),
        ("J", marked_jpeg, jpeg_base, ("copy.jpg", "copy.png.jpeg", "wrong.png", "restored.JPEG")),
    ):
        for index, name in enumerate(names, 1):
            key = f"{src}-R{index}"
            label = f"Rename {name}"
            fmt = _SUFFIX_FORMATS[Path(name).suffix.lower()]
            mime = "image/" + fmt.lower()
            if mime == original[2]:
                observe(key, label, (name, original[1], original[2]), src, base)
                continue
            with operation(f"{key} {label}"):
                try:
                    status = _check_file_type(client, "/detect", (name, original[1], mime), False)
                except AssertionError as exc:
                    record(key, False, src, label, "-", "-", "-", str(exc))
                else:
                    record(key, True, src, label, "-", "-", "-", f"rejected HTTP {status}")

    # Complete three round trips in each direction without re-embedding.
    # WP-04 and WP-08 already cover both legs of P's first round, WP-07 starts J's.
    for src, current, loss, completed, destinations in (
        ("P", p_png, p_loss, 2, ("JPEG", "PNG")),
        ("J", j_png, j_loss, 1, ("PNG", "JPEG")),
    ):
        for step in range(completed, 6):
            cycle, leg = divmod(step, 2)
            fmt = destinations[leg]
            quality = (90, 75, 50)[cycle]
            label = f"{destinations[1 - leg]} -> {fmt}"
            if fmt == "JPEG":
                label += f" Q{quality}"
            current = _convert_image(current, fmt, quality)
            loss = observe(f"{src}-C{cycle + 1}{'ab'[leg]}", label, current, src, loss)

    message = report()
    require(not failures, message)
    return message


DIAGNOSTIC_CASES = frozenset({"watermark-persistence"})


CASES = (
    ("health", check_health),
    ("roundtrip-png", partial(roundtrip, fmt="PNG", payload="custom watermark")),
    ("roundtrip-jpeg", partial(roundtrip, fmt="JPEG", payload=None)),
    ("roundtrip-wav", partial(roundtrip, fmt="WAV", payload="pod-WAV")),
    ("roundtrip-mp3", partial(roundtrip, fmt="MP3", payload="\u03bc" * 64)),
    ("roundtrip-mp4", partial(roundtrip, fmt="MP4", payload="pod-MP4")),
    ("independent-jobs", isolated_jobs),
    ("malformed-upload", malformed),
    ("unsupported-media", unsupported),
    ("unknown-job", check_missing_job),
    ("file-type-mismatch", file_type_mismatch),
    ("watermark-persistence", watermark_persistence),
) + build_shared_cases(
    upload_fields=(("payload", "shared-regression"),),
    submit_png=partial(submit, payload="shared-regression"),
    verify_marked_png=partial(check_detection, marked=True, payload="shared-regression"),
)
