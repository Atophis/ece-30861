# Version 0.5 local verification evidence

- **Tested source:** `main`, `c1f7edb410ab49a7c1d045111e36351e78197a45`
- **Version directory:** `Version_0.5`
- **Execution date:** December 13, 2026 UTC
- **Environment:** Linux x86_64, Python 3.12.3; dependencies installed from
`Version_0.5/requirements.txt`; complete installed versions are in
[`installed-packages.txt`](installed-packages.txt).

This is a local execution against the source checkout, using temporary
in-process HTTP services and fixtures. It is not a GitHub Actions run or a
test of a deployed service. JSON snapshots are compact valid JSON. No generated
coverage HTML or coverage database is retained.

## Historical benchmark attribution

The retained `marking-results.json` and `detection-results.json` are unchanged,
but their `implementation` fields incorrectly say
`Version_0.4/system_service/media.py`. The benchmark modules actually imported
the Version 0.5 `system_service.media`; the incorrect string was a hardcoded
report label, not a change to the benchmark evaluation. Corrected reports and
focused attribution tests are preserved in the
[follow-up snapshot](../2026-12-13-423901d-v0.5-attribution/README.md).

## Commands and observed results

Run from `Version_0.5` with the environment above. Report paths below point to
this evidence directory.

| Command | Result |
|---|---|
| `python tester.py --quick --report regression-quick.json` | Exit 0; **35/35 passed**. |
| `python tester.py --report regression-full.json` | Exit 0; **48/48 passed**. |
| `python tester.py --all --report all-results.json` | Exit 0; **152 run, 151 passed, 1 skipped, 0 failures/errors**. The skip is `test_audio_fh.AudioFileTests.test_long_encodes_and_post_cap_signal`; run with `ECE30861_LONG_AUDIO_TESTS=1` to enable it. |
| `python -m testing.run_http_suite` | Exit 0; **16/16 required cases passed**. `watermark-persistence` remained a visible diagnostic failure (**15/27 subchecks failed**); diagnostics do not affect the default exit. |
| `python -m testing.run_http_suite --strict` | Exit 1, as specified: same 16 required cases passed and the diagnostic failed; strict mode requires every diagnostic to pass. |
| `python -m unittest testing.test_marking_benchmark -v` and `python -m testing.marking_benchmark --output marking-results.json` | Unit tests and all automated AC-01–AC-03 benchmark cases passed: AC-01 20/20 positive + 4/4 rejection; AC-02 21/21 + 4/4; AC-03 17/17 + 2/2. Human-facing conditions remain unverified. |
| `python -m unittest testing.test_detection_benchmark -v` and `python -m testing.detection_benchmark --robustness --output detection-results.json` | Unit tests passed; AC-04 **100/100** (50 TP, 50 TN, no errors). Supplementary robustness **10/50 (20%)**, all 10 detections were MP3; this is not part of AC-04. |
| `coverage run --branch --source=. tester.py --all --report coverage-all-results.json` followed by `coverage report -m` and `coverage json` | **84.68% combined**, **87.01% statement** (3470/3988), **76.02% branch** (818/1076), using exclusions recorded in `coverage.txt`. |
| `ruff check . --select E4,E7,E9,F` | Exit 0; all configured checks passed. |
| `pip-audit -f json -o dependency-audit.json` | Exit 0; no known vulnerabilities reported in the scanned environment. |

The HTTP-suite outputs record separate fresh session IDs for default and strict
runs. Both were local HTTP execution; neither contacted an external or
production target.

## Evidence files

- Regression JSON: `regression-quick.json`, `regression-full.json`,
  `all-results.json`, and `coverage-all-results.json`.
- Detailed test logs: `regression-quick.log`, `regression-full.log`,
  `tester-all.log`, and benchmark unit-test logs.
- HTTP behavior: `http-suite-default.txt` and `http-suite-strict.txt`.
- Benchmarks: `marking-results.json`, `detection-results.json`, and their logs.
- Coverage: `coverage.json` and `coverage.txt`.
- Static checks: `ruff.txt`, `dependency-audit.json`, and `pip-audit.txt`.

The live/deployed self-test claims in the Version 0.5 README are not evidenced
by these local runs. The committed November 21 reports are separately dated
and summarized in the [verification register](../../final-verification-evidence.md).
At the time this snapshot was recorded, Version 0.5 CI was pending. Later PR
Actions results and their tested revision are recorded in the
[verification register](../../final-verification-evidence.md); they predate
the attribution fix documented in the follow-up snapshot.
