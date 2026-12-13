# Phase 6 — Final verification evidence register

**System:** AIMark Version 0.5 candidate and retained Version 0.4 baseline

**Reconciled:** December 13, 2026

**Candidate source reviewed:** `main`, commit [`c1f7edb410ab49a7c1d045111e36351e78197a45`](https://github.com/LVilleg/ece-30861/commit/c1f7edb410ab49a7c1d045111e36351e78197a45).

**Release identity:** Version 0.5 is the newer repository-evidenced candidate, not a formally confirmed final release. Deployment identity remains unverified.

This register is authoritative for the evidence available in this checkout. It
keeps Version 0.4 and Version 0.5 CI evidence separate from Version 0.5 local evidence,
distinguishes automated checks from qualitative/manual acceptance, and does
not infer deployment identity from source tests.

## Candidate Version 0.5 — local execution on December 13, 2026

| Item | Recorded evidence |
|---|---|
| Tested version and commit | `Version_0.5`; `main`, `c1f7edb410ab49a7c1d045111e36351e78197a45` |
| Environment | Linux x86_64, Python 3.12.3; dependencies installed from `Version_0.5/requirements.txt`; environment/package inventory retained. |
| Full local suite | `python tester.py --all --report all-results.json`: **152 run, 151 passed, 1 skipped, 0 failures, 0 errors**. The skip is `test_audio_fh.AudioFileTests.test_long_encodes_and_post_cap_signal`, conditional on `ECE30861_LONG_AUDIO_TESTS=1`. |
| Legacy regression | `python tester.py --quick --report regression-quick.json`: **35/35 passed**; `python tester.py --report regression-full.json`: **48/48 passed**. |
| HTTP tester | `python -m testing.run_http_suite`: **16/16 required cases passed**, with visible `watermark-persistence` diagnostic **15/27 subchecks failed**; default exit 0. `--strict`: same diagnostic outcome, exit 1. This diagnostic failure is not hidden or counted as a required-case failure. |
| AC-01–03 | `python -m unittest testing.test_marking_benchmark -v` and `python -m testing.marking_benchmark --output marking-results.json`: all checks passed. AC-01 20/20 positives + 4/4 rejections; AC-02 21/21 + 4/4; AC-03 17/17 + 2/2. Human-facing conditions remain unverified. |
| AC-04 and robustness | `python -m unittest testing.test_detection_benchmark -v` and `python -m testing.detection_benchmark --robustness --output detection-results.json`: 100/100 intact classifications; separately, 10/50 (20%) transformed marks detected. Robustness is not included in AC-04. |
| Coverage | **84.68% combined**, **87.01% statement**, **76.02% branch**, with configured exclusions. |
| Static checks | `ruff check . --select E4,E7,E9,F`: passed. `pip-audit -f json`: no known vulnerabilities in the scanned environment/dependencies. |
| Evidence snapshot | [Version 0.5 local artifacts and provenance](evidence/2026-12-13-c1f7edb-v0.5-local/README.md). |
| CI state | Subsequent PR Actions runs passed on PR head `46a8ccb` (synthetic merge checkout `9ef43c19ad2fa54dc0c966fa26c94b8b646b83f0`); see the separate CI section below. The benchmark-path correction is commit `423901d`; its new Actions runs currently show `action_required` with zero jobs, so no CI result is claimed for that correction. |

These AC benchmarks exercise the metadata-based `system_service/media.py`
implementation. They do not measure equivalent performance of the browser,
CLI, wavelet/Fibonacci, ultrasonic audio, video, or standalone FH-v1 paths.

### Version 0.5 PR Actions results — December 13, 2026

The latest completed successful PR workflows before the attribution fix ran
with PR head `46a8ccba59162b3447b7fb0210ba7040b7478146`. GitHub checked out
synthetic merge commit `9ef43c19ad2fa54dc0c966fa26c94b8b646b83f0`, whose parents
are base `c1f7edb410ab49a7c1d045111e36351e78197a45` and that PR head. All eight
jobs in the Python and marking workflows succeeded:

- [Python Automated Tests run 49131872235](https://github.com/LVilleg/ece-30861/actions/runs/49131872235): V0.5 `--all` **152 run, 151 passed, 1 skipped, 0 failures/errors**. The skip is `test_audio_fh.AudioFileTests.test_long_encodes_and_post_cap_signal`, enabled with `ECE30861_LONG_AUDIO_TESTS=1`. V0.4 regression, AC-04, and static-analysis jobs also succeeded.
- The V0.5 local HTTP checks reported **16/16 required cases passed**; the visible `watermark-persistence` diagnostic failed **15/27 subchecks**. Default mode exited 0; strict mode exited 1, as designed.
- V0.5 coverage: **87.01% statement**, **76.02% branch**, **84.68% combined**. V0.5 Ruff passed; pip-audit reported no known vulnerabilities among 61 scanned dependencies.
- [AC-01–03 Marking Benchmark run 49131872236](https://github.com/LVilleg/ece-30861/actions/runs/49131872236): AC-01 **20/20 positives + 4/4 rejections**, AC-02 **21/21 + 4/4**, and AC-03 **17/17 + 2/2**. Automated checks passed; human-facing acceptance remains unverified.
- The same Python workflow's V0.5 AC-04 job reported **100/100** classifications; the separate robustness experiment reported **10/50 (20%)**. It is not included in AC-04.
- Downloadable evidence: [V0.5 regression and coverage](https://github.com/LVilleg/ece-30861/actions/runs/49131872235/artifacts/16683119354), [AC-04 and robustness](https://github.com/LVilleg/ece-30861/actions/runs/49131872235/artifacts/16684070743), [Ruff and pip-audit](https://github.com/LVilleg/ece-30861/actions/runs/49131872235/artifacts/16683403967), and [AC-01–03 marking](https://github.com/LVilleg/ece-30861/actions/runs/49131872236/artifacts/16684130149).

The V0.5 benchmark JSON artifacts from these successful Actions runs still
contain the historical hardcoded `Version_0.4/system_service/media.py`
implementation label. Their commands executed from Version 0.5 and imported
Version 0.5's media module; the defect was attribution-only. The reports are
not silently rewritten. The corrected local rerun, with accurate JSON labels
and 15 focused tests, is documented in the
[attribution-fix evidence snapshot](evidence/2026-12-13-423901d-v0.5-attribution/README.md).

After commit `423901d6a0527fdf51fbc0e153084ed01fcba427`, new push and PR
workflow runs [49132720553](https://github.com/LVilleg/ece-30861/actions/runs/49132720553),
[49132720584](https://github.com/LVilleg/ece-30861/actions/runs/49132720584),
[49132724273](https://github.com/LVilleg/ece-30861/actions/runs/49132724273), and
[49132724416](https://github.com/LVilleg/ece-30861/actions/runs/49132724416)
reported `action_required` with zero jobs. No CI result is claimed for the
attribution fix; its focused unit tests and benchmark reruns were performed
locally at the recorded commit. The subsequent documentation/evidence commit
`bb7012cf728f359450c4ff099ae2218f7cb0a040` also triggered four runs:
[Python push](https://github.com/LVilleg/ece-30861/actions/runs/49133110129),
[marking push](https://github.com/LVilleg/ece-30861/actions/runs/49133110074),
[Python PR](https://github.com/LVilleg/ece-30861/actions/runs/49133114475), and
[marking PR](https://github.com/LVilleg/ece-30861/actions/runs/49133114505).
These likewise report `action_required` with zero jobs. Thus the current PR
head at that point had no completed CI result. The latest checked PR head,
`b204b5a64a0af6e04d5d0fbb4d65b7d172e07eb1`, triggered
[Python PR run 49133246226](https://github.com/LVilleg/ece-30861/actions/runs/49133246226)
and [marking PR run 49133246213](https://github.com/LVilleg/ece-30861/actions/runs/49133246213);
both report `action_required` with zero jobs. The matching push runs
[49133239855](https://github.com/LVilleg/ece-30861/actions/runs/49133239855)
and [49133239746](https://github.com/LVilleg/ece-30861/actions/runs/49133239746)
have the same state. No CI result is available for the latest PR head; the last
completed successful CI remains the pre-fix `46a8ccb` run above.

### Historical Version 0.5 report-label correction

The original local evidence snapshot for commit `c1f7edb410ab49a7c1d045111e36351e78197a45`
and the pre-fix Actions artifacts above retain their generated JSON unchanged.
Their `implementation` field incorrectly names the Version 0.4 media module;
the benchmark code imported Version 0.5's module. See the historical
[V0.5 local evidence note](evidence/2026-12-13-c1f7edb-v0.5-local/README.md)
and the corrected [rerun evidence](evidence/2026-12-13-423901d-v0.5-attribution/README.md).

## Version 0.4 main-commit CI snapshot — December 13, 2026

The preserved main-commit workflow artifacts are for `Version_0.4`,
`main`, commit `c1f7edb410ab49a7c1d045111e36351e78197a45`, on GitHub Actions
Ubuntu/Python 3.12:

- [AC-01–03 workflow run 49061847181](https://github.com/LVilleg/ece-30861/actions/runs/49061847181) passed: AC-01 20/20 positives and 4/4 rejections; AC-02 21/21 and 4/4; AC-03 17/17 and 2/2.
- [Python tests, AC-04, static-analysis run 49061847135](https://github.com/LVilleg/ece-30861/actions/runs/49061847135) passed. Regression: **146 tests, 145 passed, 1 skipped, no failures/errors**; legacy `tester.py`: **38/38 passed**. The skip is the conditional full-length FH-v1 audio test.
- AC-04: **100/100** classifications. Supplementary robustness: **10/50 (20%)**.
- Coverage: **82.00% combined**, **84.31% statement**, **73.72% branch**.
- Configured Ruff checks passed; pip-audit reported no known vulnerabilities in the scanned Python dependencies.
- Archived logs and JSON: [Version 0.4 Actions snapshot](evidence/2026-12-13-c1f7edb-v0.4-actions/README.md).

The later PR workflows in the preceding section also reran the Version 0.4
regression, AC-01–04, and static-analysis jobs; all succeeded on the PR merge
checkout. Their V0.5 artifacts are linked there. The V0.4 main-commit snapshot
above remains separately preserved.

The existing Version 0.4-specific sections below retain and detail earlier
evidence for commit `ec0ea04b59b5cf1a0b39fbf0973b73155c533768`. Do not replace
those historical reports with the newer `c1f7edb` results or attribute the
newer results to the older SHA.

## Cross-team HTTP execution evidence

| Suite owner/profile/date | Target and target release identity | Reported results | Contract mismatch / gap |
|---|---|---|---|
| AIMark-owned tester, report format 1.0.0 / `text-v1`, 2026-11-21 18:21 UTC | AIMark Elastic Beanstalk `/system`; deployed release SHA unknown. Tester URL in artifact is loopback `127.0.0.1:8001`; tester source SHA not recorded. | 15 pass, 0 fail/error/skip. Report: [`aimark-report.json`](../../Version_0.5/aimark-report.json). | November evidence, not the unverified December claim; this profile predates the current 17-case default. |
| AIMark-owned tester, report format 1.0.0 / `companion-survey-v1`, 2026-11-21 18:22 UTC | Companion Lightsail `/system`; deployed release SHA unknown. Tester source SHA not recorded. | 13 pass, 2 fail, 0 error/skip. `malformed-upload` and `multiple-files` accepted HTTP 202 instead of expected 400. Report: [`companion-report.json`](../../Version_0.5/companion-report.json). | Compatibility profile only; not full shared-contract or cross-detector conformance. |
| AIMark-owned tester, report format 1.0.0 / strict `text-v1`, 2026-11-21 18:21 UTC | Companion Lightsail `/system`; deployed release SHA unknown. Tester source SHA not recorded. | 7 pass, 8 fail, 0 error/skip. Multiple uploads returned HTTP 400 instead of expected 202; `multiple-files` returned 200 instead of 400. Report: [`companion-strict-report.json`](../../Version_0.5/companion-strict-report.json). | Optional-text profile is not compatible with observed companion survey behavior. |

The Version 0.5 README also describes December 12 suite counts of 16/1 and
13/2. Matching dated JSON or raw logs were not found; those counts remain
unverified. Its separate read-only `OPTIONS /tester/run-all` observation does
not demonstrate a suite pass or deployed commit. Reverse-direction execution
with the companion's own tester remains blocked because its confirmed tester
URL and report are unavailable.

## Release and execution identity

| Item | Recorded evidence |
|---|---|
| Release | AIMark Version 0.4 |
| Branch and tested commit | `main`, `ec0ea04b59b5cf1a0b39fbf0973b73155c533768` |
| Marking workflow | [Run 49012014128](https://github.com/LVilleg/ece-30861/actions/runs/49012014128), job [150753295601](https://github.com/LVilleg/ece-30861/actions/runs/49012014128/job/150753295601), completed December 12, 2026 |
| Python tests, AC-04 and static-analysis workflow | [Run 49012014078](https://github.com/LVilleg/ece-30861/actions/runs/49012014078), completed December 12, 2026 |
| AC-04 job | [150753294392](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294392) |
| Regression and coverage job | [150753294615](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294615) |
| Static-analysis job | [150753294732](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294732) |
| Preserved downloaded artifacts | [Evidence archive and provenance](evidence/2026-12-12-ec0ea04/README.md) |

Both workflows passed; together they comprise four successful CI jobs. Historical December 5 and December 9 results remain historical and are not reassigned to this commit.

## AC-01 through AC-03 marking benchmark

The marking benchmark used the Version 0.4 implementation modules locally in the GitHub Actions runner. It was not a local HTTP or production-deployment test. The complete JSON report contains each individual outcome, test ID, media hash, check details, environment and benchmark SHA.

| Criterion | Positive checks | Rejection checks | Machine detection | Automated result | Full original criterion |
|---|---:|---:|---:|---|---|
| AC-01 — Audio | 20/20 | 4/4 | 20/20 (100%) | PASS | PARTIAL: human-detectability not manually evaluated |
| AC-02 — Image | 21/21 | 4/4 | 21/21 (100%) | PASS | PARTIAL: human-visible inspection not evaluated |
| AC-03 — Video | 17/17 | 2/2 | 17/17 (100%) | PASS | PARTIAL: human-readable mark not evaluated |
| **Total** | **58/58** | **10/10** | **58/58 (100%)** | **PASS** | **AC-01–03 remain partial** |

Positive assertions include watermark insertion, payload recovery, machine-readable detection, valid media decoding and preservation of decoded content. Pillow independently decodes images; FFmpeg decoded frame/sample checksums are used for audio/video. All six marking benchmark unit tests passed.

The ten negative test IDs are `reject-corrupt-jpeg`, `reject-payload-jpeg`, `reject-corrupt-mp4`, `reject-payload-mp4`, `reject-corrupt-png`, `reject-payload-png`, `reject-corrupt-wav`, `reject-payload-wav`, `reject-corrupt-mp3`, and `reject-payload-mp3`. These represent 5/5 corrupted-media and 5/5 invalid-payload rejection cases.

**Stable positive test IDs** in the raw report:

- WAV: `mark-tone-0.wav` through `mark-tone-9.wav`.
- MP3: `mark-tone-0.mp3` through `mark-tone-9.mp3`.
- PNG: `mark-texture-0.png` through `mark-texture-9.png`, plus `mark-boundary-1024.png`.
- JPEG: `mark-earthrise.jpeg`, `mark-bald-eagle.jpeg`, and `mark-texture-0.jpeg` through `mark-texture-7.jpeg`.
- MP4: `mark-apollo-spacecraft.mp4`, `mark-crescent-moon.mp4`, `mark-deer-creek-falls.mp4`, and `mark-clip-0.mp4` through `mark-clip-6.mp4`.
- Individual video cases: `mark-boundary-30s.mp4`, `mark-boundary-under-half-second.mp4`, `mark-boundary-144p.mp4`, `mark-boundary-4k.mp4`, `mark-boundary-60fps.mp4`, `mark-boundary-4k60.mp4`, and `mark-boundary-with-audio.mp4`.

The 1024×1024 PNG, exactly 30-second MP4, under-0.5-second MP4, 144p MP4, 4K MP4, 60 fps MP4, short 4K-at-60-fps MP4, and MP4 containing audio all passed individually. The combined 30-second 4K 60 fps case was not tested. Preserved raw report: [marking-results.json](evidence/2026-12-12-ec0ea04/ac01-ac03-benchmark-results/marking-results.json).

## AC-04 detection benchmark

The integrated-source benchmark evaluated 100 planned classifications (50 marked and 50 unmarked) across five formats. Each format had 20 attempts: 10 true positives and 10 true negatives, with no false positives, false negatives or processing errors. Accuracy was **100% overall and per format**, exceeding the project threshold of 90%. The project threshold is an engineering criterion, not a statutory compliance threshold.

All seven AC-04 detection benchmark unit tests passed. The supplementary robustness experiment, excluded from the AC-04 acceptance calculation, detected **10/50 transformed marked files (20%)** with zero processing errors: MP3 10/10; WAV, PNG, JPEG and MP4 each 0/10. This remains a significant limitation.

The December 12 CI benchmark exercised local implementation modules, not HTTP integration or an actual deployed service. The historical December 5 report retains distinct local and local-HTTP results from its earlier tested revision. See the [benchmark report](detection-benchmark.md) and preserved [integrated AC-04 JSON](evidence/2026-12-12-ec0ea04/ac04-benchmark-results/detection-results.json).

## Regression, coverage and static validation

| Validation | Integrated result | Scope and evidence |
|---|---|---|
| Unit/integration suite | 92/92 passed; zero failures or skips | [unittest.log](evidence/2026-12-12-ec0ea04/regression-and-coverage/unittest.log); CI job 150753294615 |
| Legacy regression suite | 21/21 passed; zero failures or skips | [regression.log](evidence/2026-12-12-ec0ea04/regression-and-coverage/regression.log) and [JSON summary](evidence/2026-12-12-ec0ea04/regression-and-coverage/regression-results.json) |
| Combined coverage | 80.38% | [coverage.json](evidence/2026-12-12-ec0ea04/regression-and-coverage/coverage.json); `coverage.txt` reports the rounded whole-percent value |
| Statement coverage | 82.40% | [coverage.json](evidence/2026-12-12-ec0ea04/regression-and-coverage/coverage.json) |
| Branch coverage | 72.59% | [coverage.json](evidence/2026-12-12-ec0ea04/regression-and-coverage/coverage.json) |
| Ruff | `ruff check . --select E4,E7,E9,F`: all configured checks passed | [ruff.txt](evidence/2026-12-12-ec0ea04/static-analysis-results/ruff.txt) |
| pip-audit | No known vulnerabilities found in scanned Python dependencies | [dependency-audit.json](evidence/2026-12-12-ec0ea04/static-analysis-results/dependency-audit.json) |

The regular and legacy suites have overlapping test execution and must not be added together as a count of unique tests. Coverage uses the workflow's configured reporting exclusions for tests, testing files and docs; the coverage figures are not total system coverage. Ruff and pip-audit have limited scope and do not establish that the system is vulnerability-free or assess binary codec/unknown vulnerabilities and infrastructure comprehensively.

Relevant regression test identifiers include:

- Media: `MediaTests.test_audio_formats`, `MediaTests.test_video_formats_and_optional_audio`, `ImageTests.test_supported_image_formats`, `ImageTests.test_small_images_and_transparency`, `ImageTests.test_jpeg_recompression`.
- API/media validation: `test_upload_limit_checks_actual_bytes_on_both_routes`, `test_oversized_request_headers_return_413`, `test_invalid_media_and_payload`, `test_invalid_files_and_payload`.
- Session isolation: `test_external_sessions_and_anonymous_jobs_keep_separate_results`, `test_job_pending_result_and_session_isolation`, `test_unknown_external_session_header_is_not_registered_implicitly`.
- Tester target restriction: `test_unapproved_target_is_rejected_before_contact`, `test_explicit_empty_allowlist_denies_all_despite_environment`, `test_environment_can_restrict_known_companion_before_contact`.

## Normal-path and failure-path evidence

The automated marking cases verify successful jobs/embedding and detection, payload recovery, decoding and media-content preservation across all five formats. AC-04 contains marked and unmarked inputs and reports TP/TN/FP/FN/errors. Negative marking paths verify malformed media and invalid/overlong payload rejection. The regression job additionally exercises invalid uploads, size enforcement, session isolation and approved tester-target restrictions. The results are evidence for the named tested cases, not exhaustive fuzzing, load testing or proof against all adversarial media.

The local HTTP test evidence predates this integrated run: on December 5, 2026, the AC-04 HTTP benchmark used a temporary loopback service mounted under `/system`, on commit `5723ecaa623541fb26ab6d9fe3b0538deb7a5f6f`. It is not a test of a production deployment. No December 12 deployed-service test or production build identity was provided.

## Reproduction

From `Version_0.4`, install the declared dependencies and run the local checks:

```bash
python -m pip install -r requirements.txt
python -m unittest testing.test_marking_benchmark -v
python -m testing.marking_benchmark --output marking-results.json
python -m unittest testing.test_detection_benchmark -v
python -m testing.detection_benchmark --robustness --output detection-results.json
python tester.py --quick
python tester.py
```

For CI-equivalent regression and coverage, install `coverage` and use the exact commands in [python-tests.yml](../../.github/workflows/python-tests.yml). For an HTTP integration run, follow [detection-benchmark.md](detection-benchmark.md); use only a target you control and record whether it is local or deployed, its build identity, and the run date.

## Automated results versus manual and deployment acceptance

- **Automated PASS:** AC-01, AC-02 and AC-03 marking benchmark checks on this test corpus.
- **Full acceptance PARTIAL:** AC-01–03 original human-detectability/readability conditions remain unverified. Metadata-based marks do not inherently create visible or audible marks.
- **AC-04 PASS (scoped):** 100% accuracy on the evaluated intact-media dataset; this does not establish transformation robustness or field accuracy.
- **Outstanding technical gaps:** 20% detection on tested transformations; no demonstrated separate video audio-track mark; combined 30-second 4K60 untested; dataset representativeness and watermark interoperability remain limited/unverified.
- **Outstanding release evidence:** no verified production URL/build identity, production health/API check, deployment security review or actual production-service benchmark was provided.

## Phase 6 report cross-reference

| Report question | Relevant evidence |
|---|---|
| Q1.1 — Complete-system summary | Version 0.4 system and scope in [requirements matrix](requirements-matrix.md); this register's release identity and criteria results |
| Q1.2 — Final scope, deviations, and known limitations | [Known limitations](known-limitations.md); automated/manual distinction above |
| Q2.2 — Completed design and engineering records | Versioned source links in [requirements matrix](requirements-matrix.md), preserved benchmark reports and CI artifacts |
| Q4.1 — Automated test runner and execution instructions | Reproduction commands above; [marking benchmark](marking-benchmark.md), [detection benchmark](detection-benchmark.md) |
| Q4.2 — Final functional and system validation | AC-01–04 results and boundary/failure-path evidence above |
| Q4.3 — Regression validation | 92 unit/integration and 21 legacy results, with overlap caveat |
| Q4.4 — Static validation | Ruff and pip-audit results above |
| Q8.1 — Regulatory compliance evidence | [Regulatory compliance case](regulatory-compliance-case.md); partial alignment only |
| Q9.2 — Security evidence and residual risk | [Cybersecurity case](cybersecurity-case.md); scoped tests and unresolved risks |
| Q11.1 — References | This register's commit-specific source links, workflow/job links and archived artifacts |

## Source and methodology links

- [AC-01–03 benchmark implementation](../../Version_0.4/testing/marking_benchmark.py), [unit tests](../../Version_0.4/testing/test_marking_benchmark.py), and [workflow](../../.github/workflows/marking-benchmark.yml).
- [AC-04 benchmark implementation](../../Version_0.4/testing/detection_benchmark.py), [unit tests](../../Version_0.4/testing/test_detection_benchmark.py), and [integrated report](evidence/2026-12-12-ec0ea04/ac04-benchmark-results/detection-results.json).
- [Regression and static workflow](../../.github/workflows/python-tests.yml).
- [Integrated CI evidence archive](evidence/2026-12-12-ec0ea04/README.md).
