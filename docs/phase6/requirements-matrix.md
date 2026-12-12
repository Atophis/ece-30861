# Phase 6 · AIMark requirements traceability matrix

**Course:** ECE 30861 — Software Engineering  
**System:** AIMark, Version 0.4  
**Assessment date:** December 9, 2026  
**Baseline:** Phase 2 common specification, Sections 3 and 4; Phase 5 status and pod decisions.  
**Release status:** Candidate assessment; final integrated commit and production validation pending.

## 1. Purpose and status definitions

This matrix traces the four original pod requirements to their acceptance criteria, implementation, verification tests, observed results and remaining deviations. It preserves the original acceptance criteria rather than silently replacing them with the behavior of the current implementation. The metadata-based API and the legacy browser workflow are evaluated separately where their behavior differs.

- **Pass (scoped):** the stated acceptance threshold has been demonstrated within the documented test scope.
- **Partial:** functionality is demonstrated, but at least one original acceptance condition, boundary, inspection or other necessary verification remains incomplete.
- **Pending:** evidence is unavailable or the check has not yet been performed on the relevant release.

The rows below summarize the specification. The identifiers are unchanged. Supplemental checks in Section 4 are not new pod requirements or acceptance criteria.

## 2. Requirements verification matrix

| Requirement and source | Original acceptance criterion | Implementation and interface | Verification evidence | Assessment and remaining work |
|---|---|---|---|---|
| **REQ-01 — Audio marking.** Mark synthetic WAV and MP3 audio in a machine-readable form detectable as artificially generated or manipulated. Phase 2 §3.1; Article 50(2) project objective. | **AC-01:** Mark a set of unmarked synthesized audio files covering all supported formats. All outputs should contain a watermark; the original evaluation requires manual human-detectability inspection. | API: [media.py](../../Version_0.4/system_service/media.py) (ID3 TXXX records), [api.py](../../Version_0.4/system_service/api.py); legacy: `watermark.py`, `detection.py`. API operations: create job, poll, retrieve result, detect. | [V1](#v1-regression-test-run): `MediaTests.test_audio_formats`, `test_short_audio_is_padded`, `test_invalid_audio_and_video_are_errors`; `SystemMediaTests.test_all_formats_preserve_playback_and_unicode_payload`. [V2](#v2-ac-04-benchmark): 10/10 marked WAV and 10/10 marked MP3 detected per run. | **Partial.** Machine-readable audio marking and detection demonstrated for tested inputs. Manual human-detectability inspection is not established by the API evidence; metadata-only marking is distinct from the legacy audible tone. Actual provider-output integration and broader audio data remain unverified. |
| **REQ-02 — Image marking.** Mark PNG and JPEG images in a machine-readable form detectable as artificially generated or manipulated. Phase 2 §3.1; Article 50(2) project objective. | **AC-02:** Mark unmarked openly licensed PNG/JPEG images of varied sizes and colors; preserve valid, displayable images similar to the input; include a human-detectable mark under the original evaluation. | API: [media.py](../../Version_0.4/system_service/media.py) (PNG tEXt and JPEG APP15 records), [api.py](../../Version_0.4/system_service/api.py); legacy: `watermark.py`, `detection.py`. | [V1](#v1-regression-test-run): `ImageTests.test_supported_image_formats`, `test_stock_image_roundtrips`, `test_small_images_and_transparency`, `test_jpeg_recompression`, `test_invalid_inputs_raise_instead_of_returning_false`; API playback/payload test. [V2](#v2-ac-04-benchmark): 10/10 marked PNG and 10/10 marked JPEG detected per run. | **Partial.** Marking, decoding/displayability and intact detection are supported by tests. Metadata-only API marking does not demonstrate a human-visible mark. The original image size assumptions and quality criteria require reconciliation with the current design; manual inspection and a broader representative image dataset are pending. |
| **REQ-03 — Video marking.** Mark MP4 video content in a machine-readable form detectable as artificially generated or manipulated. Phase 2 §3.1; Article 50(2) project objective. | **AC-03:** Output MP4 files must remain playable and contain machine-readable and human-readable marks. Detect the machine-readable mark in at least 90% of marked videos. Specified limits: 30 seconds, 4K, 60 fps; boundaries: exactly 30 seconds, under 0.5 seconds, 144p. | API: [media.py](../../Version_0.4/system_service/media.py) (MP4 freeform metadata), [api.py](../../Version_0.4/system_service/api.py); legacy: `watermark.py`, `detection.py`. | [V1](#v1-regression-test-run): `MediaTests.test_video_formats_and_optional_audio`, `test_stock_video_roundtrips`, `test_invalid_audio_and_video_are_errors`; API playback/payload test. [V2](#v2-ac-04-benchmark): 10/10 intact marked MP4 detected in each run. | **Partial.** Playback and intact detection are demonstrated on evaluated inputs. Full boundary suite, actual AI-generated video dataset, human-readable mark in the API output, and separate marking of the video audio track are not established. The 10/10 result meets the numerical detection component for this dataset, not the entire AC-03. |
| **REQ-04 — Detection.** Determine whether a standardized mark is present in WAV, MP3, PNG, JPEG or MP4 and report the result. Phase 2 §3.1; Article 50(2) project objective. | **AC-04:** At least 90% correct classifications on a labeled dataset containing marked and unmarked files across all five formats. The original specification also identifies small image/video boundary cases and an aspirational future target of 99.99%. | API: [media.py](../../Version_0.4/system_service/media.py), [api.py](../../Version_0.4/system_service/api.py), `POST /detect`; legacy: `detection.py`. | [V2](#v2-ac-04-benchmark): 100/100 correct in process and 100/100 correct via local HTTP (same paired dataset; independent interface runs). [V1](#v1-regression-test-run): benchmark unit tests, invalid-input and HTTP round-trip tests. | **Pass (scoped).** The 90% MVP accuracy threshold is met on the documented intact API dataset. Legacy detector accuracy, all small-input boundaries, independent field datasets, authenticity and production performance are not established. The 99.99% figure is a future aspiration, not a revised acceptance threshold. |

**Coverage summary:** 4/4 original requirements are linked to at least one executed test and acceptance criterion. This is traceability coverage, not evidence that all four acceptance criteria have passed in full. One criterion has a scoped quantitative pass; three remain partial against the original wording. No requirement is silently removed or renumbered.

## 3. Evidence register

### V1. Regression test run

- Date: December 9, 2026.
- Command from `Version_0.4`: `python -m unittest discover -v`.
- Observed local environment: Windows, Python 3.13.
- Observed result: **86 tests passed; zero failures or errors; 34.485 seconds.**
- The test run includes legacy marking, detection, cross-team HTTP testing, tester lifecycle, companion profiles, session isolation, input validation, shared client checks, and benchmark accounting tests.
- Primary test locations: [testing/](../../Version_0.4/testing/), [tester_service/](../../Version_0.4/tester_service/), and [test_cross_team.py](../../Version_0.4/test_cross_team.py). Legacy test cases are in [testing/legacy_cases.py](../../Version_0.4/testing/legacy_cases.py).
- Resource warnings and a Starlette deprecation warning were present; simulated exceptions in abort-handling tests were expected. The suite completed successfully.
- The exact commit SHA for the supplied local log was not recorded here. Do not attribute these results to an untested final release.

### V2. AC-04 benchmark

- Date: December 5, 2026.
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

The seven benchmark unit tests passed in V1: confusion matrix/rates, non-Boolean or failed detection, failed embedding and false positives, HTTP round-trip under a prefix, manifest, missing sources and inclusive threshold comparison.

**Separate robustness finding:** 10/50 marked files retained detectable marks after the tested transformations (20%). This is a material limitation, not part of the original intact AC-04 score. See the benchmark report for transformation details. A negative result does not establish human authorship; a positive result does not authenticate AI provenance.

### V3. Continuous integration and static analysis

- December 9, 2026: the CI upgrade was reported green, its pull request opened, and artifacts collected by the contributor. The workflow is [python-tests.yml](../../.github/workflows/python-tests.yml) on the CI upgrade branch until merged into the release baseline.
- Intended checks: Version 0.4 regression tests and coverage, AC-04 benchmark and separate robustness experiment, Ruff and pip-audit.
- The earlier CI execution exposed four F401 unused-import findings. The subsequent import cleanup caused an indirect `TargetJobError` dependency to fail; switching `cross_team.py` to import directly from `tester_service.checks` corrected the observed failure. V1 records the successful local rerun.
- CI run URL: https://github.com/LVilleg/ece-30861/actions/runs/48289352278
- CI pull request URL: https://github.com/LVilleg/ece-30861/pull/8
- Evidence artifacts: `regression-and-coverage`, `ac04-benchmark-results`, `static-analysis-results` (workflow artifact names). Record the actual coverage and dependency audit results from the downloaded artifacts before making numeric or vulnerability-free claims.
- Remote CI success is contributor-reported here; the logs and artifact contents have not been independently inspected for this matrix.

### V4. Shared interface and cross-team evidence

- Current candidate contract: [system OpenAPI](../../Version_0.4/system_service/openapi.yaml).
- V1 includes `CrossTeamTests.test_real_http_round_trip_and_report`, `test_system_session_errors_and_job_link_resolution`, `ServicePairTests.test_setup_run_and_retrieve_across_two_origins`, and `CompanionProfileHttpTests.test_one_tester_runs_full_text_suite_on_two_origins_and_prefixes`.
- The above establishes local integration and protocol behavior in the tested scenarios. It does not prove that two independent watermark algorithms recognize each other's marks or that a remote podmate deployment conforms in full.
- Final deployed system URL, target build identifier and final cross-team execution report: **pending**.

## 4. Supplemental verification and interface traceability

These rows link supporting controls and contract behavior to the original requirements. They do not replace the pod's acceptance criteria.

| Operation / quality check | Related requirements | Test evidence (V1 unless noted) | Assessment |
|---|---|---|---|
| `GET /health`; published API schema | REQ-01–04 | `SystemHttpTests.test_served_schema_describes_the_mounted_contract`; shared health check infrastructure | Local contract exercised; verify actual production health and schema. |
| `POST /watermark-jobs`; poll `GET /watermark-jobs/{jobId}`; retrieve `GET /watermark-jobs/{jobId}/result` | REQ-01–03 | `SystemHttpTests.test_scoped_job_links_pending_result_and_roundtrip`; `CrossTeamTests.test_job_pending_result_and_session_isolation` | Tested locally, including pending result and scope behavior; verify the final release over HTTP. |
| `POST /detect`; recover embedded payload; clean file negative | REQ-01–04 | `SystemMediaTests.test_all_formats_preserve_playback_and_unicode_payload`; `SystemHttpTests.test_scoped_job_links_pending_result_and_roundtrip`; V2 | Demonstrated on tested API files. Original generator/payload contract and final pod agreement need explicit comparison with current OpenAPI. |
| Repeatable result and correct recovered payload | REQ-01–04 | `SharedCaseTests.test_repeatable_download_passes_identical_bytes_and_checks_profile_payload`, `test_repeatable_download_rejects_changed_but_decodable_png_bytes`, `test_repeatable_download_rejects_incorrect_recovered_payload` | Tester oracle checks demonstrated; independent production conformance still pending. |
| Invalid media and payload; invalid upload | REQ-01–04 | `SystemHttpTests.test_invalid_media_and_payload`; `SystemMediaTests.test_invalid_files_and_payload`; `WebTests.test_invalid_uploads_and_download_state`; `ImageTests.test_invalid_inputs_raise_instead_of_returning_false` | Local negative-path tests passed; does not establish resistance to all malformed media. |
| Upload limits and oversized request rejection | REQ-01–04 | `SystemHttpTests.test_upload_limit_checks_actual_bytes_on_both_routes`; `CrossTeamTests.test_scaled_project_file_limit_on_both_upload_routes`; `WebTests.test_oversized_request_headers_return_413` | Scaled and actual-byte checks exercised. Production limits, concurrent load and resource exhaustion remain to verify. |
| Job/session isolation | REQ-01–04 | `SystemHttpTests.test_external_sessions_and_anonymous_jobs_keep_separate_results`; `test_unknown_external_session_header_is_not_registered_implicitly`; cross-team scope tests | Tested API isolation; does not establish legacy UI isolation, authentication or privacy guarantees. |
| Approved tester targets and error handling | REQ-01–04 | `TargetConfigurationTests.test_unapproved_target_is_rejected_before_contact`; `TesterLifecycle.test_pass_fail_system_and_transport_errors_do_not_abort` | Tested target restrictions and error recovery; complete SSRF and deployment security assessment remain separate. |
| Watermark robustness | REQ-01–04 | V2 separate transformation experiment | 20% retained; significant residual limitation, not a new AC-04 threshold. |

The original Phase 2 interface included an API-key security scheme and generator/payload details. Later pod decisions prioritized dynamic over static watermarks. These are versioned specification questions: compare the final approved common contract with the candidate OpenAPI and record any agreed deviations; do not assume the older contract or the newer implementation automatically supersedes the other.

## 5. Remaining verification and release gates

| Gap | Affected requirements | Proposed closure / evidence |
|---|---|---|
| Original manual human-detectable marks vs metadata-only API | REQ-01–03 | Obtain manual inspection evidence for the intended workflow or record an explicitly approved pod change to AC-01–03. Keep API and legacy results distinct. |
| Video duration, resolution, frame rate and audio track | REQ-03 | Execute documented tests for exactly 30 s, under 0.5 s, 144p, 4K and 60 fps, with expected handling agreed for out-of-range cases; verify audio-track marking if required by final pod scope. |
| Small images/video and image dimension assumption | REQ-02, REQ-04 | Resolve the Phase 2 model's 1024×1024 image assumption against the current behavior and test agreed minimum dimensions. |
| Real-world evaluation and transformations | REQ-01–04 | Expand independently sourced media, add transformed clean controls, and evaluate the actual intended marking/detection implementation. |
| Final contract and security verification | REQ-01–04 | Compare approved common OpenAPI, authentication, payload fields and errors; repeat contract and isolation tests on the final candidate. Review [cybersecurity case](cybersecurity-case.md). |
| Final release and production evidence | REQ-01–04 | Record release branch/tag/SHA, deployed URL and build identity; rerun CI and deployment tests; link actual reports and record residual deviations. |

These follow-up items are proposed engineering work, not claims that they were completed or assigned. If a gap cannot be closed before submission, record it explicitly in the final limitations document rather than changing its status to pass.

## 6. Related documents and maintenance

- Phase 2 common specification, §§3.1, 3.3, 4.1–4.3 and 5.1; Phase 5 submission, §§6.2 and 7.1–7.2 (course submission records).
- [AC-04 benchmark and evidence](detection-benchmark.md).
- [Cybersecurity case](cybersecurity-case.md) and [regulatory compliance case](regulatory-compliance-case.md) (Phase 6 documentation contributions; links resolve once integrated).
- [Known limitations](known-limitations.md) (planned companion document).

Update this matrix when a requirement, acceptance criterion, test or release changes. Keep the original identifiers stable, record approved changes, link evidence for the exact evaluated version, and preserve historical results instead of overwriting them with unrelated results.

**Conclusion:** All four original requirements are traceable to implementation and test evidence. The controlled AC-04 experiment satisfies its quantitative acceptance threshold. AC-01 through AC-03 have substantial implementation evidence but incomplete verification against the original criteria. Final integrated-release and deployment verification remain necessary; this matrix does not establish full EU AI Act compliance.
