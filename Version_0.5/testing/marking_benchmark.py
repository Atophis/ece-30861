"""AC-01–03 API marking benchmark; run from Version_0.5.

Automated checks do not replace the original manual human-mark inspection.
"""
import argparse
from collections import Counter
from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
from io import BytesIO
import json
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

import httpx
import imageio_ffmpeg
from PIL import Image

from testing import detection_benchmark as base
from system_service import media

CRITERION = {"wav": "AC-01", "mp3": "AC-01", "png": "AC-02",
             "jpeg": "AC-02", "mp4": "AC-03"}
PAYLOAD = "Phase 6 marking verification"


def implementation_label(base_url=None):
    if base_url is not None:
        return base_url
    module_path = Path(media.__file__).resolve()
    repository_root = Path(__file__).resolve().parents[2]
    return module_path.relative_to(repository_root).as_posix()


def recipes():
    """Reuse AC-04's 50 originals; add explicit size and video boundaries."""
    yield from base.recipes()
    yield {"name": "boundary-1024.png", "width": 1024, "height": 1024,
           "pattern": "checks", "seed": 42, "mode": "RGB"}
    for label, size, rate, duration in (
        ("30s", "320x180", 24, "30"),
        ("under-half-second", "320x180", 24, "0.25"),
        ("144p", "256x144", 24, "1"),
        ("4k", "3840x2160", 24, "0.5"),
        ("60fps", "320x180", 60, "1"),
        ("4k60", "3840x2160", 60, "0.25"),
    ):
        yield {"name": f"boundary-{label}.mp4", "boundary": label,
               "lavfi": f"testsrc2=size={size}:rate={rate}",
               "options": ["-t", duration, "-c:v", "libx264", "-preset", "ultrafast",
                           "-pix_fmt", "yuv420p"]}
    yield {"name": "boundary-with-audio.mp4", "boundary": "video with audio track",
           "lavfi": "testsrc2=size=320x180:rate=24",
           "options": ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
                       "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"]}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def decoded_signature(data, name, root):
    """Use independent decoders; compare actual pixels or decoded A/V frames."""
    ext = name.rsplit(".", 1)[1]
    if ext in ("png", "jpeg"):
        with Image.open(BytesIO(data)) as image:
            image.load()
            expected = "PNG" if ext == "png" else "JPEG"
            if image.format != expected:
                raise ValueError(f"Expected {expected}, got {image.format}")
            return {"format": image.format, "size": list(image.size), "mode": image.mode,
                    "pixel_sha256": digest(image.tobytes())}
    path = root / ("decode." + ext)
    path.write_bytes(data)
    result = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error", "-xerror",
         "-threads", "1", "-i", str(path), "-map", "0:v?", "-map", "0:a?",
         "-threads", "1", "-f", "framemd5", "-"],
        capture_output=True, timeout=120, check=True,
    )
    lines = result.stdout.decode("ascii").splitlines()
    frames = [line for line in lines if line.strip() and not line.startswith("#")]
    if not frames:
        raise ValueError("No decoded frames/samples")
    return {"frame_records": len(frames), "framemd5_sha256": digest(result.stdout)}


def positive(system, recipe, root, review_dir=None):
    name = recipe["name"]
    ext = name.rsplit(".", 1)[1]
    row = {"test_id": "mark-" + name, "criterion": CRITERION[ext], "format": ext,
           "source": name, "boundary": recipe.get("boundary"), "outcome": "fail",
           "checks": {}, "error": None}
    start = perf_counter()
    raw = None
    stage = "source"
    try:
        raw = base.source(recipe, root)
        row["source_sha256"] = digest(raw)
        row["source_bytes"] = len(raw)
        stage = "original decode"
        before = decoded_signature(raw, name, root)
        stage = "clean detection"
        clean = system.detect(raw, name)
        row["checks"]["original_unmarked"] = clean.get("detected") is False
        stage = "embedding"
        marked = system.embed(raw, name, PAYLOAD)
        row["marked_sha256"] = digest(marked)
        row["marked_bytes"] = len(marked)
        row["checks"]["output_nonempty_and_changed"] = bool(marked) and marked != raw
        stage = "output decode"
        after = decoded_signature(marked, name, root)
        row["checks"]["output_decodable"] = True
        row["checks"]["decoded_content_preserved"] = before == after
        row["source_signature"] = before
        row["output_signature"] = after
        stage = "marked detection"
        detection = system.detect(marked, name)
        row["checks"]["machine_mark_detected"] = detection.get("detected") is True
        row["checks"]["payload_recovered"] = detection.get("payload") == PAYLOAD
        row["checks"]["media_kind_correct"] = detection.get("mediaKind") == base.MIME[ext].split("/")[0]
        stage = "manual review export"
        if review_dir is not None:
            dest = review_dir / ext
            dest.mkdir(parents=True, exist_ok=True)
            (dest / ("original-" + name)).write_bytes(raw)
            (dest / ("marked-" + name)).write_bytes(marked)
        row["outcome"] = "pass" if all(row["checks"].values()) else "fail"
    except Exception as exc:
        row["error"] = f"{stage}: {type(exc).__name__}: {exc}"
    row["seconds"] = perf_counter() - start
    return row, raw


def negative(system, name, data, payload, case, remote):
    ext = name.rsplit(".", 1)[1]
    row = {"test_id": f"reject-{case}-{ext}", "criterion": CRITERION[ext],
           "format": ext, "outcome": "fail", "error": None}
    start = perf_counter()
    try:
        system.embed(data, name, payload)
        row["error"] = "Invalid input was accepted"
    except httpx.HTTPStatusError as exc:
        row["http_status"] = exc.response.status_code
        if remote and exc.response.status_code == 400:
            row["outcome"] = "pass"
        else:
            row["error"] = str(exc)
    except ValueError as exc:
        if not remote and not isinstance(exc, media.UnsupportedMedia):
            row["outcome"] = "pass"
        else:
            row["error"] = str(exc)
    except Exception as exc:
        row["error"] = f"Unexpected {type(exc).__name__}: {exc}"
    row["seconds"] = perf_counter() - start
    return row


def summarize(positives, negatives):
    groups = {}
    for criterion in dict.fromkeys(CRITERION.values()):
        cases = [row for row in positives if row["criterion"] == criterion]
        bad_inputs = [row for row in negatives if row["criterion"] == criterion]
        count = len(cases)
        passed = sum(row["outcome"] == "pass" for row in cases)
        detected = sum(row.get("checks", {}).get("machine_mark_detected") is True for row in cases)
        rejected = sum(row["outcome"] == "pass" for row in bad_inputs)
        detection_rate = detected / count if count else 0
        detection_target = 0.90 if criterion == "AC-03" else 1.0
        # All supplemental preservation and rejection checks are intentionally strict.
        automatic_pass = bool(count and bad_inputs and passed == count and
                              rejected == len(bad_inputs) and detection_rate >= detection_target)
        groups[criterion] = {"positive_attempts": count, "positive_passed": passed,
                             "positive_failed": count - passed, "machine_detected": detected,
                             "machine_detection_rate": detection_rate,
                             "detection_target": detection_target,
                             "negative_attempts": len(bad_inputs), "negative_passed": rejected,
                             "negative_failed": len(bad_inputs) - rejected,
                             "automated_checks_pass": automatic_pass,
                             "manual_human_detectability": "not evaluated",
                             "full_acceptance_status": "partial" if automatic_pass else "not established"}
    return groups


def run(system, root, remote=False, review_dir=None):
    manifest = list(recipes())
    positives, negatives = [], []
    tested = set()
    for recipe in manifest:
        row, raw = positive(system, recipe, root, review_dir)
        positives.append(row)
        ext = row["format"]
        if ext not in tested and raw is not None:
            negatives.append(negative(system, recipe["name"], b"not media", PAYLOAD, "corrupt", remote))
            negatives.append(negative(system, recipe["name"], raw, "x" * 65, "payload", remote))
            tested.add(ext)
    for ext in sorted(set(CRITERION) - tested):
        for case in ("corrupt", "payload"):
            negatives.append({"test_id": f"reject-{case}-{ext}", "criterion": CRITERION[ext],
                              "format": ext, "outcome": "fail", "error": "No valid source generated"})
    summary = summarize(positives, negatives)
    formats = {}
    for ext in CRITERION:
        rows = [row for row in positives if row["format"] == ext]
        formats[ext] = {"attempts": len(rows), "outcomes": dict(Counter(row["outcome"] for row in rows)),
                        "detected": sum(row["checks"].get("machine_mark_detected") is True for row in rows)}
    return {"dataset": manifest, "criteria": summary, "formats": formats,
            "positive_results": positives, "negative_results": negatives,
            "automated_checks_pass": all(row["automated_checks_pass"] for row in summary.values()),
            "limitations": ["Human-visible/audible marks not evaluated; metadata-only marking is not proof of them.",
                            "Individual 30s, 4K and 60fps cases plus short 4K60; combined 30s 4K60 untested.",
                            "Decoded audio-track preservation is not proof of a separate audio-track mark.",
                            "Controlled fixtures and synthetic inputs; no independent AI-provider sample corpus.",
                            "Not a production load test or substitute for the pod's required tester report."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", help="Optional system API URL including /system if mounted")
    parser.add_argument("--output", type=Path, default=Path("marking-results.json"))
    parser.add_argument("--review-dir", type=Path, help="Optional original/marked pairs for human inspection")
    args = parser.parse_args()
    started = datetime.now(timezone.utc).isoformat()
    start = perf_counter()
    client = nullcontext()
    if args.base_url:
        url = httpx.URL(args.base_url)
        if url.scheme not in ("http", "https") or not url.host or url.userinfo or url.query or url.fragment:
            parser.error("Use an HTTP(S) system URL without credentials, query or fragment")
        client = httpx.Client(base_url=url, timeout=30,
                              trust_env=url.host not in ("localhost", "127.0.0.1", "::1"))
    with TemporaryDirectory() as directory, client as connection:
        report = run(base.HttpSystem(connection) if connection is not None else media,
                     Path(directory), bool(args.base_url), args.review_dir)
    report.update(started_utc=started, elapsed_seconds=perf_counter() - start,
                  benchmark_git_sha=base.git_sha(), implementation=implementation_label(args.base_url),
                  implementation_git_sha=None if args.base_url else base.git_sha(), python=platform.python_version(),
                  packages={name: version(name) for name in ("numpy", "Pillow", "mutagen", "imageio-ffmpeg", "httpx")},
                  ffmpeg=imageio_ffmpeg.get_ffmpeg_version())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for criterion, row in report["criteria"].items():
        print(f"{criterion}: {row['positive_passed']}/{row['positive_attempts']} positive checks; "
              f"{row['machine_detection_rate']:.1%} detection; "
              f"{row['negative_passed']}/{row['negative_attempts']} rejection checks; "
              f"automated={'PASS' if row['automated_checks_pass'] else 'FAIL'}; "
              f"full acceptance={row['full_acceptance_status']} (manual pending)")
    for row in report["positive_results"] + report["negative_results"]:
        if row["outcome"] != "pass":
            print(row["test_id"], row.get("error") or row.get("checks"))
    print(f"Report: {args.output}; elapsed {report['elapsed_seconds']:.2f}s")
    return 0 if report["automated_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
