# Version 0.4 verification evidence

- **Tested source:** `main`, `c1f7edb410ab49a7c1d045111e36351e78197a45`
- **Version directory:** `Version_0.4`
- **Execution date:** December 13, 2026 (GitHub Actions UTC timestamps)
- **Environment:** `ubuntu-latest`, Python 3.12; dependencies from `Version_0.4/requirements.txt`.

These are downloaded artifacts from the latest successful workflows on the
identified source commit. The JSON files are compacted but remain valid JSON.
The original historical snapshot in
[`2026-12-12-ec0ea04`](../2026-12-12-ec0ea04/README.md) is unchanged.

## Stable Actions evidence

- [AC-01–AC-03 marking run 49061847181](https://github.com/LVilleg/ece-30861/actions/runs/49061847181), job [150915050627](https://github.com/LVilleg/ece-30861/actions/runs/49061847181/job/150915050627): succeeded.
- [Python tests, AC-04 and static analysis run 49061847135](https://github.com/LVilleg/ece-30861/actions/runs/49061847135): succeeded.
  - Regression job [150915050526](https://github.com/LVilleg/ece-30861/actions/runs/49061847135/job/150915050526).
  - AC-04 job [150915050343](https://github.com/LVilleg/ece-30861/actions/runs/49061847135/job/150915050343).
  - Static analysis job [150915049968](https://github.com/LVilleg/ece-30861/actions/runs/49061847135/job/150915049968).

## Observed results

- Unit and integration suite: **146 run; 145 passed, 1 skipped, 0 failures, 0 errors**. The skipped case is the conditional full-length FH-v1 audio stress test (`ECE30861_LONG_AUDIO_TESTS=1`).
- `tester.py` full legacy/browser/CLI suite: **38/38 passed**, with no failures, errors or skips.
- AC-01: 20/20 positive, 4/4 rejection; AC-02: 21/21 positive, 4/4 rejection; AC-03: 17/17 positive, 2/2 rejection. All automated marking checks passed. The human-facing acceptance conditions were not evaluated by these CI jobs.
- AC-04: **100/100** classifications (50 true positives, 50 true negatives, no false positives, false negatives or processing errors).
- Supplementary metadata-mark robustness: **10/50 (20%)** transformed marked files remained detectable; 40 were missed; 0 processing errors. This is separate from AC-04.
- Coverage, with the workflow's configured exclusions: **82.00% combined**, **84.31% statement** (3198/3793 statements), **73.72% branch** (780/1058 branches).
- Configured Ruff checks passed. pip-audit scanned 61 Python dependencies and reported no known vulnerabilities.

## Commands and retained artifacts

The workflow commands are preserved in
[`.github/workflows/python-tests.yml`](../../../../.github/workflows/python-tests.yml)
and [`.github/workflows/marking-benchmark.yml`](../../../../.github/workflows/marking-benchmark.yml).
The workflows at this tested revision validated Version 0.4 only.

- `ac01-ac03-benchmark-results/`: marking JSON and console log.
- `ac04-benchmark-results/`: AC-04/robustness JSON and console log.
- `regression-and-coverage/`: unit/integration log, legacy regression JSON/log, coverage JSON and text.
- `static-analysis-results/`: Ruff output and pip-audit JSON.

Coverage JSON was retained without generated HTML. This evidence is source-level
CI on the runner; it is not evidence of a deployed build, live cross-team run,
or manual human-detectability inspection.
