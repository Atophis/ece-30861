# Phase 6 – AIMark Cybersecurity Case

**Project:** AIMark | **Course:** ECE 30861 | **Reconciled:** December 13, 2026

**Scope:** Version 0.5 candidate source at `main`, commit [`c1f7edb410ab49a7c1d045111e36351e78197a45`](https://github.com/LVilleg/ece-30861/commit/c1f7edb410ab49a7c1d045111e36351e78197a45), with Version 0.4 behavior and historical evidence retained.

**Status:** Local/CI source evidence reviewed. No production security review, deployment identity verification, or residual-risk acceptance is established.

## 1. Purpose and scope

AIMark provides distinct browser/CLI, HTTP API, and standalone FH-v1 marking
paths for WAV, MP3, PNG, JPEG and MP4. This case evaluates confidentiality,
integrity and availability across the legacy browser, per-upload progress path,
HTTP system service, HTTP tester, SQLite state, temporary files, media
dependencies, and approved external targets. The deployment configuration is
an obligation to verify, not assumed secure.

This case uses the preserved Version 0.4 Actions results and Version 0.5 local
test evidence recorded in the [verification register](final-verification-evidence.md).
It is not a penetration test or certification. Source checks did not verify
deployed controls.

## 2. Architecture and trust boundaries

```mermaid
flowchart TD
    U[Browser/API clients] -->|uploads and IDs| B[Network boundary]
    B --> F[Legacy Flask browser]
    B --> S[HTTP system API]
    B --> T[HTTP tester API]
    subgraph H[One application host / deployment boundary]
        F -->|standard form fallback| G[Shared process globals: temp_file / original_name]
        F -->|progress-enabled upload ID| P[Per-upload progress/result temporary files]
        F -->|video/audio/image processing| C[Media codecs and temporary work files]
        S -->|validate, watermark, detect| C
        S --> J[(SQLite system job database)]
        T --> R[(SQLite tester session/report database)]
        T --> W[Background tester execution process]
        F --> Q[Browser regression runner process]
        W -->|one active run; 600 s limit| T
        Q -->|one active run; 180 s limit| F
    end
    W -->|approved target URLs; HTTP(S)| X[External pod system services]
    U -.->|download with upload identifier; no user auth| P
    U -.->|shared fallback download| G
```

Client uploads, filenames, payloads, job identifiers, session headers and target service responses are untrusted. The public network, the boundary between application users, the application-to-storage interface and the tester's outbound HTTP connection are relevant trust boundaries. The browser and HTTP API use different watermarking implementations; evidence for one does not automatically establish security of the other.

## 3. Protected assets and security objectives

| Asset | Security objective |
|---|---|
| Uploaded and watermarked media | Prevent unintended disclosure, modification and cross-user access. |
| Watermark and detection result | Maintain correct detection and avoid unsupported authenticity claims. |
| Job identifiers, sessions and test reports | Prevent unauthorized access, interference and misleading results. |
| CPU, memory, storage and network capacity | Maintain availability under invalid or excessive requests. |
| Application source and dependencies | Reduce exploitable defects and known dependency vulnerabilities. |

The threat model considers anonymous users, concurrent legitimate users, malicious uploaders, untrusted external services and parties modifying marked media. Administrative compromise and sophisticated forensic attacks have not been evaluated.

## 4. Threat and risk assessment

Ratings are qualitative and provisional: High denotes potentially serious disclosure, integrity failure or service disruption; Medium denotes more limited or conditional impact. Likelihood is estimated from the observed design and test evidence, not measured incident frequency. Status describes the evidence available, not a guarantee of security.

| ID | Threat / affected component | Likelihood | Impact | Priority | Evidence and current status |
|---|---|---|---|---|---|
| SEC-01 | Shared fallback download state exposes or mixes files; a leaked progress ID exposes that upload's status/result | Possible | High | High | V0.5 adds per-upload temporary files, but fallback globals remain. IDs are not authentication. `WatermarkProgressTests` cover overlapping uploads and expiry locally, not authorization or deployment isolation. |
| SEC-02 | Large, concurrent, or repeated uploads exhaust memory, disk, CPU, or codecs; video re-encoding raises resource cost | Possible | High | High | 500 MiB browser file cap/501 MiB request cap and API size checks exist. No sustained load, quota, rate-limit or production codec isolation evidence. |
| SEC-03 | Forged watermark causes misleading positive detection | Possible | High | High | API uses recognizable metadata records; cryptographic provenance/authentication has not been demonstrated. |
| SEC-04 | Editing or transcoding removes the watermark | Demonstrated | High | High | AC-04 robustness experiment detected only 10/50 transformed marked files. |
| SEC-05 | Media or session data intercepted in transit | Conditional | High | High | Earlier deployment documentation included HTTP URLs. Final HTTPS enforcement is unverified. |
| SEC-06 | Source media, job artifacts, progress results, or reports persist beyond intended lifetime or are accessible to host users | Possible | High | High | V0.5 API source/payload are cleared after processing; results/errors persist in SQLite. Browser progress results expire after one hour with cleanup on later upload; this is not secure deletion. DB/filesystem permissions and deployment retention unverified. |
| SEC-07 | Tester induced to contact unauthorized network targets (SSRF) or escape allowlist through redirects | Possible | High | High | Target allowlist/rejection-before-contact tests pass locally. Redirect restrictions, DNS rebinding defenses, and deployment egress controls remain unverified. |
| SEC-08 | Vulnerable third-party media or web dependencies | Possible | High | High | CI includes pip-audit; release-specific audit output must be reviewed. Binary codec vulnerabilities are not fully covered by Python package auditing. |
| SEC-09 | Unauthorized retrieval or interference with jobs, tester reports, or upload-ID results | Possible | High | High | SQLite/session isolation tests and progress regression tests exist; IDs do not authenticate users. Anonymous access and deployment controls need review. |
| SEC-10 | Malformed media or expensive codec input triggers processing failure or parser vulnerability | Possible | Medium–High | High | Invalid media, oversized upload and benchmark rejection tests pass. Fuzzing, process isolation and production codec behavior are not demonstrated. |
| SEC-11 | Public `/tester/run-all` or browser tester endpoints are abused to consume worker/CPU resources or disclose test output | Possible | High | High | `/tester/run-all` accepts a single active run per instance and has a 600-second worker limit; browser tester has a separate 180-second limit. Authentication, rate limiting, instance-wide concurrency, and deployed authorization were not verified. |

## 5. Implemented controls and verification evidence

| Control | Evidence from passing automated tests or analysis | Limitation |
|---|---|---|
| API session and job isolation | `test_external_sessions_and_anonymous_jobs_keep_separate_results`; `test_job_pending_result_and_session_isolation`; `test_unknown_external_session_header_is_not_registered_implicitly` passed in the integrated regression job. | Does not establish isolation of legacy browser downloads or all anonymous access paths. |
| Upload limits and input validation | `test_upload_limit_checks_actual_bytes_on_both_routes`; `test_oversized_request_headers_return_413`; `test_invalid_media_and_payload`; `test_invalid_files_and_payload` passed. The marking benchmark also passed all 5/5 corrupted-media and all 5/5 invalid-payload rejection cases. | Does not demonstrate resistance to sustained load or all malicious codec inputs. |
| Tester target restrictions | `test_unapproved_target_is_rejected_before_contact`; `test_explicit_empty_allowlist_denies_all_despite_environment`; `test_environment_can_restrict_known_companion_before_contact` passed in the integrated regression job. | Production configuration and redirect handling require separate review. |
| Error handling and report integrity | `test_pass_fail_system_and_transport_errors_do_not_abort`; `test_invalid_final_report_is_an_error_and_body_is_preserved`; `test_abort_and_concurrent_requests` | Does not establish protection from deliberate report tampering. |
| Per-upload browser progress/result behavior | `testing.test_watermark_progress.WatermarkProgressTests.test_overlapping_uploads_and_duplicate_job_id`; `test_expired_progress_is_unavailable_and_pruned_on_new_upload`; 4 progress tests passed in V0.5 local suite. | Confirms local implementation behavior only. IDs are bearer-like identifiers, not authentication; expiry cleanup is not secure erasure; fallback shared globals remain. |
| Tester run concurrency and timeout | `testing.test_run_all_endpoint` and tester-runner regression; source config sets one active run and 600-second worker limit for `/tester/run-all`, 180 seconds for browser runs. | Implemented limits are not proof of protection against multiple worker processes, distributed instances, rate exhaustion or unauthorized access. |
| API job source cleanup | `system_service/jobs.py` clears stored source/payload after processing while retaining result/error metadata. | Source inspection; filesystem/SQLite deletion semantics and secure erasure are not established. |
| Static checks and dependency auditing | Integrated CI job [150753294732](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294732) passed configured Ruff checks; pip-audit reported no known vulnerabilities in the scanned Python dependencies. | Static linting is not a security scanner; dependency audits cover only known advisories in the scanned dependencies and do not comprehensively evaluate codecs or infrastructure. |
| Detection integrity under intact round trips | Integrated [AC-04 benchmark](evidence/2026-12-12-ec0ea04/ac04-benchmark-results/detection-results.json): 100/100 intact-media classifications correct across five formats. | Measures detection of AIMark's own marks, not authenticity, forgery resistance or production performance. |

On December 12, 2026, the integrated GitHub Actions workflow on Ubuntu/Python 3.12 passed all four CI jobs across the marking and Python test workflows. The regression job passed **92 unit and integration tests** and **21 legacy regression tests**, with no failures or skips. Coverage was 80.38% combined, 82.40% statement, and 72.59% branch using configured exclusions. The marking benchmark passed **5/5 corrupted-media** and **5/5 invalid-payload** rejection cases. Ruff's configured checks passed, and pip-audit reported no known vulnerabilities in scanned Python dependencies. The AC-04 benchmark achieved 100% intact-media classification accuracy; supplementary robustness detection remained 20%. See [run 49012014128](https://github.com/LVilleg/ece-30861/actions/runs/49012014128), [run 49012014078](https://github.com/LVilleg/ece-30861/actions/runs/49012014078), and [preserved artifacts](evidence/2026-12-12-ec0ea04/README.md). These are source-level CI results, not production-service results.

The separate Version 0.5 local run on `c1f7edb` completed 152 tests (151
passed, one conditional long-audio test skipped), passed Ruff and pip-audit,
and measured 84.68% combined, 87.01% statement and 76.02% branch coverage.
Its default HTTP suite passed all 16 required cases while the visible
`watermark-persistence` diagnostic failed 15/27 subchecks; strict mode exited 1.
These results are local source evidence only and are archived in the
[Version 0.5 evidence snapshot](evidence/2026-12-13-c1f7edb-v0.5-local/README.md).

## 6. Watermark integrity and authenticity

On December 12, the integrated-source benchmark classified 100/100 intact cases correctly across WAV, MP3, PNG, JPEG and MP4, satisfying the 90% AC-04 project threshold within the evaluated dataset. The CI benchmark runs local implementation modules and did not test HTTP or a production service. An earlier December 5 benchmark recorded 100/100 in process and through local loopback HTTP on its earlier tested revision; that is historical evidence. The integrated supplementary robustness experiment detected 10/50 transformed marked files (20%), with 40 misses and zero processing errors. The API stores watermark records in media metadata, which can be removed during processing. These results establish a material integrity limitation but do not change the primary AC-04 score. A positive result indicates detection of a recognized marking; it is not proof of AI authorship or authenticity. A negative result is not proof of human authorship.

## 7. Residual risks and release recommendations

Before unrestricted production use, the team should prioritize the following actions:

- Replace or restrict shared legacy download state and verify isolation with concurrent, independent clients (SEC-01, SEC-09).
- Confirm HTTPS-only access, secure session handling, storage permissions and a defined media retention/deletion policy (SEC-05, SEC-06).
- Verify production upload limits, request timeouts, resource quotas, rate limits, tester outbound restrictions and `/tester/run-all` authorization; test concurrent workload with non-sensitive fixtures (SEC-02, SEC-07, SEC-10, SEC-11).
- Review release dependency audit findings, codec versions and parser isolation; track unresolved findings and file-handle resource warnings (SEC-08, SEC-10).
- Investigate tamper-evident or authenticated marking and robust embedding; test against forgery, transformations and unmarked controls (SEC-03, SEC-04).

For a controlled course demonstration, use non-sensitive media, approved test targets and limited concurrent access. These restrictions reduce exposure but do not resolve the underlying risks. Record each open risk with an owner, disposition and verification evidence before release; no team acceptance of residual risks is implied by this draft.

## 8. Conclusion

AIMark Version 0.4's integrated source has automated evidence for input validation, upload-size enforcement, session isolation and approved tester target restriction; the tests and benchmarks passed in CI. Configured Ruff checks passed, pip-audit found no known vulnerabilities in its scanned Python dependencies, and AC-04 intact-media accuracy was 100%. However, supplementary robustness remained 20%; the previously disclosed legacy browser confidentiality risks, resource exhaustion, transport security, data retention, authentication, watermark forgery and production security controls remain unresolved or unverified. These results do not establish that the system is secure for unrestricted use, vulnerability-free, legally compliant or comprehensively assessed.

Version 0.5 adds per-upload browser result storage, a SQLite-backed job/session
architecture, and additional tester execution paths, but also retains the
shared fallback download state and exposes automated-run resource risks. Its
local tests and code inspection do not close authentication, retention,
multi-instance, target-redirect, or deployed-configuration gaps. SEC-11 is
therefore added for tester endpoint misuse and resource exhaustion. No
production service was contacted for this review.

See the [final verification evidence register](final-verification-evidence.md) for the consolidated Phase 6 report references and preserved CI artifacts.
