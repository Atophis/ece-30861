# Phase 6 · AIMark requirements traceability matrix

**Course:** ECE 30861 — Software Engineering  
**System:** AIMark Version 0.5 candidate; Version 0.4 retained baseline

**Reconciled:** December 13, 2026

**Baseline:** Original Phase 2 common specification, Sections 3 and 4; Phase 5 status and pod decisions.

**Candidate source reviewed:** `main`, commit [`c1f7edb410ab49a7c1d045111e36351e78197a45`](https://github.com/LVilleg/ece-30861/commit/c1f7edb410ab49a7c1d045111e36351e78197a45).

**Release status:** Version 0.5 is the newer repository-evidenced candidate, not formally confirmed by the team. Its local verification is recorded separately from Version 0.4 CI evidence. Deployed identity and qualitative acceptance remain unverified.

## 1.1 Final-candidate implementation and verification

The original REQ-01–REQ-04 and AC-01–AC-04 definitions below remain unchanged.
The detailed matrix that follows is the historical Version 0.4 evaluation;
this table adds the Version 0.5 implementation paths without treating the two
versions' algorithms or tests as interchangeable.

| Path | Version 0.4 | Version 0.5 | Evidence and scope |
|---|---|---|---|
| Browser/CLI images | Layered Fibonacci red-channel plus Haar-wavelet blue-channel marking (`layered_watermark.py`); standalone keyed/reference `spread_spectrum_watermark.py` is not the default path. | Haar-detail watermarking for still images (`wavelet_watermark.py`). The V0.4 layered modules are absent; whether this is intentional is unresolved. | V0.4 `testing.legacy_cases.ImageTests.test_stock_image_roundtrips`, `test_small_images_and_transparency`; V0.5 `testing.legacy_cases.ImageTests.test_stock_image_roundtrips`, `test_small_images_and_transparency`, `test_jpeg_encoding_rejects_lost_watermark`. V0.5 local all-suite: 152 run, 151 passed, 1 skipped. |
| Browser/CLI audio | Ultrasonic audio marking and detector. | Updated ultrasonic audio marking; independent `audio_fh/` FH-v1 implementation remains a separate workflow requiring at least 30 seconds. | `tester.py --quick`, `tester.py`, `tester.py --all`; V0.5 full-length FH-v1 stress test skipped unless `ECE30861_LONG_AUDIO_TESTS=1`. |
| Browser/CLI video | Visible grid on frames; first audio track is retained/re-encoded but not separately marked. | Haar on each frame, Fibonacci marking on the first full-size frame, and conditional ultrasonic marking of the first audio track. Video is re-encoded and may be padded. | V0.5 local unit/integration and legacy regression evidence; this does not establish deployed behavior or independent audio-track quality. |
| HTTP system API | Metadata-based implementation in `system_service/media.py`. | Same metadata-based implementation in `Version_0.5/system_service/media.py`, distinct from browser/CLI and FH-v1 algorithms. | AC-01–03/AC-04 benchmarks exercise this metadata implementation only. They do not validate the content-based paths above. |
| Browser result storage | Shared process-wide download state. | Progress-enabled requests use per-upload temporary progress/results; the standard form fallback still uses shared globals. | V0.5 `testing.test_watermark_progress.WatermarkProgressTests` and browser regression; no authentication is provided by the identifier. |
| Tester | Local and HTTP regression workflows. | Adds combined `tester.py --all` and public `/tester/run-all`, with a separate local HTTP suite. | Default HTTP runner: 16/16 required pass; `watermark-persistence` diagnostic failed 15/27 subchecks but does not fail default mode. Strict mode exits 1 on that diagnostic. |

Both browser/CLI versions accept 14 extensions: PNG/JPEG; M4A/MP3/WAV;
MP4/AVI/MOV; and MPEG-2 variants. The HTTP metadata API currently supports
PNG/JPEG/WAV/MP3/MP4 only. FH-v1 is a standalone long-form audio path, not an
API/browser algorithm. Each path's output encoding and detection limitations
are described in the version-specific guides.

Version 0.5 local benchmark results on the candidate commit: AC-01 20/20
positive and 4/4 rejection; AC-02 21/21 and 4/4; AC-03 17/17 and 2/2; AC-04
100/100. Supplementary transformation robustness was 10/50 (20%) and applies
to the metadata implementation. Coverage was 84.68% combined, 87.01% statement,
and 76.02% branch. These are local results, not V0.5 GitHub Actions or deployed
service evidence. Full details and exact artifacts are in the
[verification register](final-verification-evidence.md).

**Contract discrepancy requiring team confirmation:** the checked-in
`system_service/openapi.yaml` and implementation accept optional text
`payload` and use metadata marking. This differs from the survey fields
(`ai_status`, repeated `ai_tools`) in the shared project contract. Do not edit
a protected shared contract unilaterally or claim conformance until the pod
confirms which contract governs the final release.

## 1.2 Purpose and status definitions

This matrix traces the four original pod requirements to their acceptance criteria, implementation, verification tests, observed results and remaining deviations. It preserves the original acceptance criteria rather than silently replacing them with the behavior of the current implementation. The metadata-based API and the legacy browser workflow are evaluated separately where their behavior differs.

- **Pass (scoped):** the stated acceptance threshold has been demonstrated within the documented test scope.
- **Partial:** functionality is demonstrated, but at least one original acceptance condition, boundary, inspection or other necessary verification remains incomplete.
- **Pending:** evidence is unavailable or the check has not yet been performed on the relevant release.

The rows below summarize the specification. The identifiers are unchanged. Supplemental checks in Section 4 are not new pod requirements or acceptance criteria.

## 2. Historical Version 0.4 requirements verification matrix

| Requirement and source | Original acceptance criterion | Implementation and interface | Verification evidence | Assessment and remaining work |
|---|---|---|---|---|
| **REQ-01 — Audio marking.** Mark synthetic WAV and MP3 audio in a machine-readable form detectable as artificially generated or manipulated. Phase 2 §3.1; Article 50(2) project objective. | **AC-01:** Mark a set of unmarked synthesized audio files covering all supported formats. All outputs should contain a watermark; the original evaluation requires manual human-detectability inspection. | API: [media.py](../../Version_0.4/system_service/media.py) (ID3 TXXX records), [api.py](../../Version_0.4/system_service/api.py); legacy: `watermark.py`, `detection.py`. | [V5](#v5-ac-01-through-ac-03-marking-benchmark): 20/20 positives passed; 4/4 rejection cases passed; 100% machine detection. All six marking-benchmark unit tests passed. | **Automated validation passed; full acceptance partial.** Machine-readable marking, payload recovery, media decoding and decoded content preservation pass for the automated corpus. Metadata-only marking does not establish the original human-detectability condition. |
| **REQ-02 — Image marking.** Mark PNG and JPEG images in a machine-readable form detectable as artificially generated or manipulated. Phase 2 §3.1; Article 50(2) project objective. | **AC-02:** Mark unmarked openly licensed PNG/JPEG images of varied sizes and colors; preserve valid, displayable images similar to the input; include a human-detectable mark under the original evaluation. | API: [media.py](../../Version_0.4/system_service/media.py) (PNG tEXt and JPEG APP15 records), [api.py](../../Version_0.4/system_service/api.py); legacy: `watermark.py`, `detection.py`. | [V5](#v5-ac-01-through-ac-03-marking-benchmark): 21/21 positives passed; 4/4 rejection cases passed; 100% machine detection. Includes 1024×1024 PNG. | **Automated validation passed; full acceptance partial.** Output decoded and preserved image content in the automated cases; manual human-visible inspection remains unverified. |
| **REQ-03 — Video marking.** Mark MP4 video content in a machine-readable form detectable as artificially generated or manipulated. Phase 2 §3.1; Article 50(2) project objective. | **AC-03:** Output MP4 files must remain playable and contain machine-readable and human-readable marks. Detect the machine-readable mark in at least 90% of marked videos. Specified limits: 30 seconds, 4K, 60 fps; boundaries: exactly 30 seconds, under 0.5 seconds, 144p. | API: [media.py](../../Version_0.4/system_service/media.py) (MP4 freeform metadata), [api.py](../../Version_0.4/system_service/api.py); legacy: `watermark.py`, `detection.py`. | [V5](#v5-ac-01-through-ac-03-marking-benchmark): 17/17 positives passed; 2/2 rejection cases passed; 100% machine detection. Individual 30-second, under-0.5-second, 144p, 4K, 60-fps, short 4K60, and video-with-audio cases passed. | **Automated validation passed; full acceptance partial.** Video with audio was decoded and preserved; separate audio-track watermarking and the human-readable mark are not demonstrated. Combined 30-second 4K60 was not tested. |
| **REQ-04 — Detection.** Determine whether a standardized mark is present in WAV, MP3, PNG, JPEG or MP4 and report the result. Phase 2 §3.1; Article 50(2) project objective. | **AC-04:** At least 90% correct classifications on a labeled dataset containing marked and unmarked files across all five formats. The original specification also identifies small image/video boundary cases and an aspirational future target of 99.99%. | API: [media.py](../../Version_0.4/system_service/media.py), [api.py](../../Version_0.4/system_service/api.py), `POST /detect`; legacy: `detection.py`. | [V6](#v6-integrated-release-validation): 100/100 classifications correct, 50 TP and 50 TN; all five formats 20/20. Supplementary robustness: 10/50 marked files detected after the tested transformations (20%). | **Pass (scoped).** The 90% threshold is met on the integrated-source intact-media dataset. Transformation survival, field generalization, authenticity and production performance are not established. The 99.99% figure remains a future aspiration, not a revised threshold. |

**Coverage summary:** 4/4 original requirements are traced to implementation and integrated-source evidence. AC-01 through AC-03 passed their automated marking benchmarks, but full acceptance remains partial because human-detectability/readability requirements have not been verified. AC-04 is **Pass (scoped)** on the evaluated intact-media dataset. No requirement or acceptance criterion is silently removed or renumbered.

## 3. Evidence register

### V1. Historical regression test run

- Date: December 9, 2026 (historical; not the integrated-release run below).
- Command from `Version_0.4`: `python -m unittest discover -v`.
- Observed local environment: Windows, Python 3.13.
- Observed result: **86 tests passed; zero failures or errors; 34.485 seconds.**
- The test run includes legacy marking, detection, cross-team HTTP testing, tester lifecycle, companion profiles, session isolation, input validation, shared client checks, and benchmark accounting tests.
- Primary test locations: [testing/](../../Version_0.4/testing/), [tester_service/](../../Version_0.4/tester_service/), and [test_cross_team.py](../../Version_0.4/test_cross_team.py). Legacy test cases are in [testing/legacy_cases.py](../../Version_0.4/testing/legacy_cases.py).
- Resource warnings and a Starlette deprecation warning were present; simulated exceptions in abort-handling tests were expected. The suite completed successfully.
- The exact commit SHA for the supplied local log was not recorded. These results are preserved as historical evidence and are not attributed to the integrated commit.

### V2. Historical AC-04 benchmark

- Date: December 5, 2026 (historical benchmark execution).
- Tested commit: `5723ecaa623541fb26ab6d9fe3b0538deb7a5f6f`, based on `restructure` commit `1c9f42c5f86b43cbfd334d6055cd200b1bd3994b` (as recorded by the benchmark documentation).
- Dataset: 50 distinct originals and their 50 marked counterparts; 10 original/marked pairs per format. Five public-domain originals and 45 synthetic sources. The same dataset is evaluated separately in process and through a temporary loopback HTTP service.
- Pass rule: `(TP + TN) / all planned attempts >= 0.90`; processing failures remain in the denominator. The two runs must not be presented as 200 independent samples.

| Format | Attempts per run | TP | TN | FP | FN | Errors | Accuracy per run |
|---|---:|---:|---:|---:|---:|---:|---:|
| WAV | 20 | 10 | 10 | 0 | 0 | 0 | 100% |
| MP3 | 20 | 10 | 10 | 0 | 0 | 0 | 100% |
| PNG | 20 | 10 | 10 | 0 | 0 | 0 | 100% |
| JPEG | 20 | 10 | 10 | 0 | 0 | 0 | 100% |
| MP4 | 20 | 10 | 10 | 0 | 0 | 0 | 100% |
| **Total** | **100** | **50** | **50** | **0** | **0** | **0** | **100%** |

Artifacts: [benchmark methodology](detection-benchmark.md), [local JSON results](detection-results.json), [HTTP JSON results](detection-http-results.json), [benchmark implementation](../../Version_0.4/testing/detection_benchmark.py), [benchmark unit tests](../../Version_0.4/testing/test_detection_benchmark.py).

The seven benchmark unit tests passed in the December 9 historical regression run: confusion matrix/rates, non-Boolean or failed detection, failed embedding and false positives, HTTP round-trip under a prefix, manifest, missing sources and inclusive threshold comparison.

**Separate robustness finding:** 10/50 marked files retained detectable marks after the tested transformations (20%). This is a material limitation, not part of the original intact AC-04 score. See the benchmark report for transformation details. A negative result does not establish human authorship; a positive result does not authenticate AI provenance.

### V3. Historical CI and static-analysis evidence

- December 9, 2026: the CI upgrade was reported green, its pull request opened, and artifacts collected by the contributor. This was historical CI branch evidence; it is superseded for current integrated-release status by V5 and V6.
- Intended checks: Version 0.4 regression tests and coverage, AC-04 benchmark and separate robustness experiment, Ruff and pip-audit.
- The earlier CI execution exposed four F401 unused-import findings. The subsequent import cleanup caused an indirect `TargetJobError` dependency to fail; switching `cross_team.py` to import directly from `tester_service.checks` corrected the observed failure. V1 records the successful local rerun.
- Historical CI run URL: https://github.com/LVilleg/ece-30861/actions/runs/48289352278
- CI pull request URL: https://github.com/LVilleg/ece-30861/pull/8
- Historical evidence artifacts: `regression-and-coverage`, `ac04-benchmark-results`, `static-analysis-results`. The current integrated artifact results are reported separately in V6.

### V4. Shared interface and cross-team evidence

- Integrated source contract: [system OpenAPI](../../Version_0.4/system_service/openapi.yaml).
- V1 includes `CrossTeamTests.test_real_http_round_trip_and_report`, `test_system_session_errors_and_job_link_resolution`, `ServicePairTests.test_setup_run_and_retrieve_across_two_origins`, and `CompanionProfileHttpTests.test_one_tester_runs_full_text_suite_on_two_origins_and_prefixes`.
- The above establishes local integration and protocol behavior in the tested scenarios. It does not prove that two independent watermark algorithms recognize each other's marks or that a remote podmate deployment conforms in full.
- Final deployed system URL, target build identifier and remote cross-team execution report remain **unverified**.

### V5. AC-01 through AC-03 marking benchmark

- Date: December 12, 2026; GitHub Actions on Ubuntu with Python 3.12.16.
- Workflow run: [AC-01 to AC-03 Marking Benchmark](https://github.com/LVilleg/ece-30861/actions/runs/49012014128); job: [150753295601](https://github.com/LVilleg/ece-30861/actions/runs/49012014128/job/150753295601).
- Tested branch and commit: `main`, `ec0ea04b59b5cf1a0b39fbf0973b73155c533768`.
- AC-01: 20/20 positive checks and 4/4 rejection checks passed; 100% detection.
- AC-02: 21/21 positive checks and 4/4 rejection checks passed; 100% detection.
- AC-03: 17/17 positive checks and 2/2 rejection checks passed; 100% detection.
- All six marking benchmark unit tests passed. All seven individual boundary cases passed, including 1024×1024 PNG. A combined 30-second 4K 60 fps video was not tested.
- The benchmark invokes the Version 0.4 implementation modules locally in CI. It is not a deployed-service test or manual human-detectability inspection.
- Raw artifact `ac01-ac03-benchmark-results` is preserved at [integrated evidence](evidence/2026-12-12-ec0ea04/README.md).

### V6. Integrated-release validation

- Date: December 12, 2026; GitHub Actions on Ubuntu with Python 3.12.
- Tested branch and commit: `main`, `ec0ea04b59b5cf1a0b39fbf0973b73155c533768`; this is the integrated release commit, not the feature branch being used to revise these documents.
- [Python Automated Tests workflow](https://github.com/LVilleg/ece-30861/actions/runs/49012014078) completed successfully with three passing jobs:
  - [AC-04 Detection Accuracy Benchmark](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294392): all seven detection benchmark unit tests passed; 100/100 correct (50 TP, 50 TN, 0 FP, 0 FN, 0 errors); each format 20/20. Supplementary transformation robustness detected 10/50 (20%) with no processing errors.
  - [Version 0.4 Regression Tests](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294615): 92/92 unit and integration tests passed; legacy regression suite 21/21 passed; no failures or skips. Coverage was 80.38% combined, 82.40% statement and 72.59% branch, with configured exclusions. The two suites overlap; do not sum them as unique tests.
  - [Static Analysis and Dependency Security](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294732): configured Ruff checks passed; pip-audit reported no known vulnerabilities in its scanned Python dependencies.
- CI exercised local implementation modules and regression tests in the runner. It did not test a production deployment. The audit does not establish that the system is vulnerability-free or assess binary codec and infrastructure security comprehensively.
- The downloaded artifacts are preserved separately at [integrated evidence](evidence/2026-12-12-ec0ea04/README.md).

## 4. Supplemental verification and interface traceability

These rows link supporting controls and contract behavior to the original requirements. They do not replace the pod's acceptance criteria.

| Operation / quality check | Related requirements | Test evidence | Assessment |
|---|---|---|---|
| `GET /health`; published API schema | REQ-01–04 | `SystemHttpTests.test_served_schema_describes_the_mounted_contract`; integrated regression job in V6 | Local contract exercised; production health and schema remain unverified. |
| `POST /watermark-jobs`; poll `GET /watermark-jobs/{jobId}`; retrieve `GET /watermark-jobs/{jobId}/result` | REQ-01–03 | `SystemHttpTests.test_scoped_job_links_pending_result_and_roundtrip`; `CrossTeamTests.test_job_pending_result_and_session_isolation`; V5 local module benchmark | Local job/result and pending behavior exercised; V5 is local module execution, not deployed HTTP. |
| `POST /detect`; recover embedded payload; clean file negative | REQ-01–04 | `SystemMediaTests.test_all_formats_preserve_playback_and_unicode_payload`; V5 and V6 | Intact machine-readable round trip demonstrated. Human readability, interoperability and production execution remain separate gaps. |
| Repeatable result and correct recovered payload | REQ-01–04 | `SharedCaseTests.test_repeatable_download_passes_identical_bytes_and_checks_profile_payload`, `test_repeatable_download_rejects_changed_but_decodable_png_bytes`, `test_repeatable_download_rejects_incorrect_recovered_payload`; V6 regression run | Tester oracle checks passed in the integrated-source regression run; independent production conformance remains unverified. |
| Invalid media and payload; invalid upload | REQ-01–04 | `SystemHttpTests.test_invalid_media_and_payload`; `SystemMediaTests.test_invalid_files_and_payload`; `WebTests.test_invalid_uploads_and_download_state`; `ImageTests.test_invalid_inputs_raise_instead_of_returning_false`; V6 | Integrated-source negative-path tests passed; this does not establish resistance to all malformed media. |
| Upload limits and oversized request rejection | REQ-01–04 | `SystemHttpTests.test_upload_limit_checks_actual_bytes_on_both_routes`; `CrossTeamTests.test_scaled_project_file_limit_on_both_upload_routes`; `WebTests.test_oversized_request_headers_return_413`; V6 | Integrated-source scaled and actual-byte checks passed. Production limits, concurrent load and resource exhaustion remain to verify. |
| Job/session isolation | REQ-01–04 | `SystemHttpTests.test_external_sessions_and_anonymous_jobs_keep_separate_results`; `test_unknown_external_session_header_is_not_registered_implicitly`; cross-team scope tests; V6 | Integrated-source API isolation tests passed; this does not establish legacy UI isolation, authentication or privacy guarantees. |
| Approved tester targets and error handling | REQ-01–04 | `TargetConfigurationTests.test_unapproved_target_is_rejected_before_contact`; `TesterLifecycle.test_pass_fail_system_and_transport_errors_do_not_abort`; V6 | Integrated-source target restriction and error-recovery tests passed; complete SSRF and deployment security assessment remain separate. |
| Watermark robustness | REQ-01–04 | V6 separate transformation experiment | 20% retained; significant residual limitation, excluded from the primary AC-04 threshold. |

The original Phase 2 interface included an API-key security scheme and generator/payload details. Later pod decisions prioritized dynamic over static watermarks. These are versioned specification questions: compare the final approved common contract with the integrated OpenAPI and record any agreed deviations; do not assume the older contract or the newer implementation automatically supersedes the other.

## 5. Remaining verification and release gates

| Gap | Affected requirements | Proposed closure / evidence |
|---|---|---|
| Human-detectability/readability for AC-01–03 | REQ-01–03 | Obtain manual inspection evidence or record an explicitly approved pod change; retain separate API and legacy behavior. |
| Separate video audio-track mark and combined maximum video boundary | REQ-03 | Determine whether separate audio-track marking is required and test it; combined 30-second 4K60 remains untested. Individual 30 s, under 0.5 s, 144p, 4K, 60 fps, short 4K60 and video-with-audio cases passed V5. |
| Small images and full image-quality assumptions | REQ-02, REQ-04 | 1024×1024 PNG passed V5; reconcile other Phase 2 size assumptions and agreed minimum dimensions. |
| Real-world evaluation and transformations | REQ-01–04 | Expand independently sourced media, add transformed clean controls, and evaluate the actual intended marking/detection implementation. |
| Final contract and security verification | REQ-01–04 | Compare approved common OpenAPI, authentication, payload fields and errors; repeat contract and isolation tests on the final candidate. Review [cybersecurity case](cybersecurity-case.md). |
| Production and cross-team deployment evidence | REQ-01–04 | Record deployment URL/build identity and run the cross-team suite against an authorized deployed target. Integrated-source CI evidence is available; deployed behavior remains unverified. |

These follow-up items are proposed engineering work, not claims that they were completed or assigned. If a gap cannot be closed before submission, record it explicitly in the final limitations document rather than changing its status to pass.

## 6. Related documents and maintenance

- Phase 2 common specification, §§3.1, 3.3, 4.1–4.3 and 5.1; Phase 5 submission, §§6.2 and 7.1–7.2 (course submission records).
- [AC-04 benchmark and evidence](detection-benchmark.md).
- [Cybersecurity case](cybersecurity-case.md).
- [Regulatory compliance case](regulatory-compliance-case.md).
- [Known limitations](known-limitations.md).
- [Final verification evidence register](final-verification-evidence.md) and [preserved integrated CI artifacts](evidence/2026-12-12-ec0ea04/README.md).

Update this matrix when a requirement, acceptance criterion, test or release changes. Keep the original identifiers stable, record approved changes, link evidence for the exact evaluated version, and preserve historical results instead of overwriting them with unrelated results.

**Conclusion:** All four requirements are traceable and automated validation on the integrated `main` commit is complete. AC-01 through AC-03 passed their automated marking benchmarks but remain partial against the original human-detectability/readability conditions. AC-04 is Pass (scoped) on the evaluated dataset; 20% transformation robustness remains a material limitation. Production deployment, manual acceptance and specified residual checks remain open. This matrix does not establish full EU AI Act compliance.
