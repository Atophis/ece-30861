# Phase 6 — AC-01 to AC-03 marking benchmark

Candidate test implementation. No final-release results are asserted by this document.
The benchmark covers the metadata-based Version 0.4 API, not the legacy browser codec.
It complements the existing AC-04 detection benchmark and the required pod tester.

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

## Human-mark inspection and known gaps

The original acceptance criteria require manual human-detectability inspection (AC-01),
a human-detectable image mark (AC-02), and a human-readable video mark (AC-03). The API stores
metadata marks without changing decoded content. A machine-detectable metadata record does not
establish an audible/visible mark. Record the intended workflow and inspect exported samples
with ordinary viewers/players, or document an approved specification change. Do not label
these criteria as fully passed on automated evidence alone. Decoded video audio preservation
also does not establish separate audio-track marking. The original final shared specification
should be consulted for any additional boundaries and inspection conditions.

## Evidence for Q4.2

The JSON report includes per-criterion/format counts, individual checks, input/output hashes,
error details, environment, UTC start time, and benchmark Git SHA. Use the CI artifact
`ac01-ac03-benchmark-results`, which includes JSON and console log. The workflow uses the
local API implementation modules; use `--base-url` for separate deployed-service evidence.
Record final release, run URL/date, observed counts and manual inspection results separately.
The process returns nonzero if an automated check fails. A passing automated gate is not
full acceptance: the report keeps each criterion partial pending manual evaluation.
