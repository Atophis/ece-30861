# Phase 6 — AC-01 to AC-03 marking benchmark

**Reconciled result:** Version 0.5 local benchmark on `main`, commit
[`c1f7edb410ab49a7c1d045111e36351e78197a45`](https://github.com/LVilleg/ece-30861/commit/c1f7edb410ab49a7c1d045111e36351e78197a45),
passed all automated checks: AC-01 20/20 positives + 4/4 rejections; AC-02
21/21 + 4/4; AC-03 17/17 + 2/2. Human-facing conditions remain unverified.
This benchmark exercises the metadata-based `system_service/media.py` path,
not the browser/CLI wavelet, Fibonacci, ultrasonic-audio or FH-v1 methods.
Version 0.4's prior CI run is preserved below as historical evidence.

## Version 0.5 local execution — December 13, 2026

The run used Linux x86_64/Python 3.12.3 and dependencies from
`Version_0.5/requirements.txt`. Commands:

```bash
python -m unittest testing.test_marking_benchmark -v
python -m testing.marking_benchmark --output marking-results.json
```

| Criterion | Positive checks | Rejection checks | Detection | Automated result | Full original criterion |
|---|---:|---:|---:|---|---|
| AC-01 — Audio | 20/20 | 4/4 | 20/20 | PASS | Partial: human-detectability not evaluated |
| AC-02 — Image | 21/21 | 4/4 | 21/21 | PASS | Partial: human-visible inspection not evaluated |
| AC-03 — Video | 17/17 | 2/2 | 17/17 | PASS | Partial: human-readable mark not evaluated |
| **Total** | **58/58** | **10/10** | **58/58** | **PASS** | **AC-01–03 remain partial** |

All six benchmark unit tests passed. The JSON report records stable case IDs,
per-case assertions, environment, and benchmark SHA. Artifacts and provenance:
[Version 0.5 local evidence](evidence/2026-12-13-c1f7edb-v0.5-local/README.md)
and [`marking-results.json`](evidence/2026-12-13-c1f7edb-v0.5-local/marking-results.json).
This was not GitHub Actions, a production service, or manual human-mark
inspection. New V0.5 CI benchmark results remain pending.

## Setup and execution

Copy this package's paths into the repository root. The existing AC-04 implementation
and its fixtures must remain present at `Version_0.4/testing/`. From the repository root:

```powershell
cd Version_0.4
python -m pip install -r requirements.txt
python -m unittest testing.test_marking_benchmark -v
python -m testing.marking_benchmark --output marking-results.json
```

For a running API, use its actual API base, including `/system` when applicable:

```powershell
python -m testing.marking_benchmark --base-url http://127.0.0.1:8000/system --output marking-http-results.json
```

For manual review, add `--review-dir marking-review` to export original/marked pairs.
The benchmark uses temporary files for decoding. The remote mode creates watermark jobs
and does not delete them; use a course-approved test service, not an unrelated service.
A remote result cannot establish its deployed commit; record deployment identity separately.

## Dataset and automated checks

The benchmark reuses the AC-04 source recipes (50 originals, 10 per format; public-domain
fixtures and deterministic synthetic media). It adds one 1024×1024 PNG and seven MP4 cases:
30 seconds, under 0.5 seconds, 144p, 4K, 60 fps, short 4K at 60 fps, and video with audio.
A combined 30-second 4K60 stress case is not tested. No claim is made that this corpus
represents real AI-generator output. The test payload is fixed for reproducibility.

| Criterion | Planned positive cases | Automated evidence |
|---|---:|---|
| AC-01 | 20 (WAV, MP3) | Mark insertion, intact detection, payload recovery, independent audio decoding and preservation |
| AC-02 | 21 (PNG, JPEG) | Mark insertion, intact detection, payload recovery, independent pixel decoding and preservation |
| AC-03 | 17 (MP4) | Mark insertion, intact detection, payload recovery, independent frame/sample decoding and preservation; boundary cases |

Two additional negative checks per format exercise corrupt data and overlong payload rejection
(10 total). Local checks expect ValueError; HTTP checks expect HTTP 400. Failures in media
creation, embedding, detection, or decoding stay in the denominator. A successful positive
case requires an originally unmarked file, changed/nonempty output, valid decoding, preserved
content, detection, correct recovered payload, and correct media kind. For PNG/JPEG, compare
Pillow mode, dimensions and decoded pixel SHA-256. For WAV/MP3/MP4 compare FFmpeg decoded
frame/sample checksum streams. Exact decoded preservation is a deliberately strict supplemental
check for this metadata-based design, not a new pod acceptance threshold.

AC-01/02 require all tested marked outputs to be detected for the automated check; AC-03's
original numerical detection component is >=90%. The combined automated gate also requires
all supplemental positive and negative checks to pass; this is stricter than AC-03's detection
threshold. Reports preserve all individual outcomes and the numerical rate separately.

## Integrated-release execution — December 12, 2026

GitHub Actions ran the benchmark on Ubuntu with Python 3.12.16 against the integrated `main`
commit `ec0ea04b59b5cf1a0b39fbf0973b73155c533768`. The [workflow run](https://github.com/LVilleg/ece-30861/actions/runs/49012014128)
and [benchmark job](https://github.com/LVilleg/ece-30861/actions/runs/49012014128/job/150753295601)
completed successfully. These checks use the implementation modules from that checkout inside
CI. They are neither a local HTTP integration run nor a test of the deployed production service.

| Criterion | Positive cases passed | Rejection cases passed | Detection rate | Automated status | Original full acceptance |
|---|---:|---:|---:|---|---|
| AC-01 — Audio | 20/20 | 4/4 | 100% | PASS | Partial; manual human-detectability not evaluated |
| AC-02 — Image | 21/21 | 4/4 | 100% | PASS | Partial; human-visible inspection not evaluated |
| AC-03 — Video | 17/17 | 2/2 | 100% | PASS | Partial; human-readable mark not evaluated |
| **Total** | **58/58** | **10/10** | **100%** | **PASS** | **AC-01–03 remain partial** |

All six `testing.test_marking_benchmark` unit tests passed. Positive checks include mark
insertion, payload recovery, machine detection, media decoding and preservation of decoded
content. Rejection cases included five corrupted-media and five invalid-payload cases.

The following individual boundary cases passed:

- 1024×1024 PNG.
- Exactly 30-second MP4; MP4 shorter than 0.5 seconds; 144p MP4; 4K MP4; 60 fps MP4.
- Short 4K video at 60 fps and MP4 video containing audio.

The combined 30-second 4K 60 fps stress case was not tested. Passing decoded-content
preservation for the video-with-audio case does not establish a separate watermark on the
audio track. The CI benchmark did not perform manual human-detectability inspection.

The raw `ac01-ac03-benchmark-results` artifact, including JSON and console log, is preserved
with its run and commit metadata in [integrated CI evidence](evidence/2026-12-12-ec0ea04/README.md).
See the [final verification evidence register](final-verification-evidence.md) for the complete
release evidence and report-section cross-reference.

## Human-mark inspection and known gaps

The original acceptance criteria require manual human-detectability inspection (AC-01),
a human-detectable image mark (AC-02), and a human-readable video mark (AC-03). The API stores
metadata marks without changing decoded content. A machine-detectable metadata record does not
establish an audible/visible mark. The December 12 run did not perform manual inspection.
Record any later inspection with its method, samples and observer; do not label the original
human-facing conditions passed on automated evidence alone. Decoded video audio preservation
also does not establish separate audio-track marking. The combined 30-second 4K60 stress case
remains untested.

## Evidence for Q4.2

The JSON report includes per-criterion/format counts, stable individual test IDs, input/output
hashes, error details, environment, UTC start time, and benchmark Git SHA. The preserved CI
artifact `ac01-ac03-benchmark-results` includes JSON and console log. The December 12 workflow
uses local API implementation modules; `--base-url` is a separate HTTP mode and was not used
for this integrated CI evidence. Such a run against a service you control would still need
its own deployment identity to establish what was tested. The process returns nonzero if an
automated check fails. The report records automated PASS and full acceptance PARTIAL pending
manual evaluation for each criterion.
