# Version 0.5 benchmark attribution correction

- **Tested source:** `423901d6a0527fdf51fbc0e153084ed01fcba427`
- **Version directory:** `Version_0.5`
- **Execution date:** December 13, 2026 UTC
- **Environment:** Linux x86_64, Python 3.12.3; dependencies installed from
  `Version_0.5/requirements.txt`; complete package inventory is in
  [`environment.txt`](environment.txt).

Both reports now derive `implementation` from the imported
`system_service.media` module and record
`Version_0.5/system_service/media.py`. Supplying `--base-url` continues to
record the requested remote URL. The datasets, thresholds, and numerical
evaluation logic were not changed.

## Commands and results

Run from `Version_0.5`:

| Command | Result |
|---|---|
| `python -m unittest testing.test_marking_benchmark testing.test_detection_benchmark -v` | **15 tests passed**, including local module-path and remote URL attribution checks. |
| `python -m testing.marking_benchmark --output marking-results.json` | AC-01: 20/20 positives + 4/4 rejections; AC-02: 21/21 + 4/4; AC-03: 17/17 + 2/2. All automated checks passed. |
| `python -m testing.detection_benchmark --robustness --output detection-results.json` | AC-04: **100/100** (50 TP, 50 TN); separate supplementary robustness: **10/50 (20%)**, all detections MP3. |

Both JSON reports contain the full tested commit in `benchmark_git_sha` and
`implementation_git_sha`. Manual human-detectability/readability conditions
remain unverified. These are local benchmark runs, not deployed-service tests.

## Retained files

- `marking-results.json`, `marking-benchmark.log`
- `detection-results.json`, `detection-benchmark.log`
- `attribution-tests.log`
- `environment.txt`

The earlier Version 0.5 reports remain preserved at their original paths and
are explicitly identified as having an incorrect implementation label in
their accompanying evidence README and the verification register.
