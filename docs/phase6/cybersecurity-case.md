# Phase 6 – AIMark Cybersecurity Case

**Project:** AIMark | **Course:** ECE 30861 | **Date:** December 12, 2026
**Scope:** AIMark Version 0.4 integrated source on `main`, commit [`ec0ea04b59b5cf1a0b39fbf0973b73155c533768`](https://github.com/LVilleg/ece-30861/commit/ec0ea04b59b5cf1a0b39fbf0973b73155c533768), plus disclosed legacy and deployment risks.
**Status:** Integrated-source validation evidence reviewed; production security verification and residual-risk acceptance remain pending.

## 1. Purpose and scope

AIMark embeds and detects machine-readable watermarks in WAV, MP3, PNG, JPEG and MP4 files (REQ-01–REQ-04). This case evaluates the confidentiality of uploaded media, integrity of watermarking and detection results, and availability of the system. It covers the legacy browser application, the HTTP system service, the HTTP tester, media processing dependencies and stored job data. The production hosting configuration is included as a verification obligation, not assumed to be secure.

This case is based on the Phase 5 disclosed limitations and December 12 integrated-source benchmark, regression, coverage and static-analysis evidence. It is not a penetration test or certification. The CI jobs exercised repository code in GitHub Actions on Ubuntu/Python 3.12; they did not test a production deployment.

## 2. Architecture and trust boundaries

```mermaid
flowchart TD
    U[Browser and API clients] --> W[Web entry point]
    subgraph S[Application hosting boundary]
        W --> L[Legacy Flask browser application]
        W --> A[FastAPI system service]
        W --> T[HTTP tester service]
        L --> M[Legacy media processing and download state]
        A --> P[API media validation and processing]
        A --> D[(Job and session storage)]
        T --> R[(Test sessions and reports)]
    end
    T --> X[Approved external system services]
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
| SEC-01 | Legacy shared download state exposes or mixes users' files | Possible | High | High | Phase 5 LIM-02 documents global `temp_file` and `original_name`. Final fix not verified. |
| SEC-02 | Large or repeated uploads exhaust resources | Possible | High | High | Request-size and actual-byte limit tests pass. Rate limiting, quotas and concurrent load remain unverified. |
| SEC-03 | Forged watermark causes misleading positive detection | Possible | High | High | API uses recognizable metadata records; cryptographic provenance/authentication has not been demonstrated. |
| SEC-04 | Editing or transcoding removes the watermark | Demonstrated | High | High | AC-04 robustness experiment detected only 10/50 transformed marked files. |
| SEC-05 | Media or session data intercepted in transit | Conditional | High | High | Earlier deployment documentation included HTTP URLs. Final HTTPS enforcement is unverified. |
| SEC-06 | Stored media retained or accessed beyond intended lifetime | Possible | High | High | Prior review identified SQLite-backed job storage. Retention, deletion and host access controls require verification. |
| SEC-07 | Tester induced to contact unauthorized network targets (SSRF) | Possible | High | High | Target allowlist and rejection-before-contact tests pass. Redirect and deployment egress protections are not established by those tests. |
| SEC-08 | Vulnerable third-party media or web dependencies | Possible | High | High | CI includes pip-audit; release-specific audit output must be reviewed. Binary codec vulnerabilities are not fully covered by Python package auditing. |
| SEC-09 | Unauthorized retrieval or interference with API jobs | Possible | High | High | Session isolation tests pass; authorization properties of anonymous jobs and production access controls need review. |
| SEC-10 | Malformed media triggers processing errors or parser vulnerabilities | Possible | Medium–High | High | Invalid media and payload tests pass. Fuzzing and process isolation have not been demonstrated. |

## 5. Implemented controls and verification evidence

| Control | Evidence from passing automated tests or analysis | Limitation |
|---|---|---|
| API session and job isolation | `test_external_sessions_and_anonymous_jobs_keep_separate_results`; `test_job_pending_result_and_session_isolation`; `test_unknown_external_session_header_is_not_registered_implicitly` passed in the integrated regression job. | Does not establish isolation of legacy browser downloads or all anonymous access paths. |
| Upload limits and input validation | `test_upload_limit_checks_actual_bytes_on_both_routes`; `test_oversized_request_headers_return_413`; `test_invalid_media_and_payload`; `test_invalid_files_and_payload` passed. The marking benchmark also passed all 5/5 corrupted-media and all 5/5 invalid-payload rejection cases. | Does not demonstrate resistance to sustained load or all malicious codec inputs. |
| Tester target restrictions | `test_unapproved_target_is_rejected_before_contact`; `test_explicit_empty_allowlist_denies_all_despite_environment`; `test_environment_can_restrict_known_companion_before_contact` passed in the integrated regression job. | Production configuration and redirect handling require separate review. |
| Error handling and report integrity | `test_pass_fail_system_and_transport_errors_do_not_abort`; `test_invalid_final_report_is_an_error_and_body_is_preserved`; `test_abort_and_concurrent_requests` | Does not establish protection from deliberate report tampering. |
| Static checks and dependency auditing | Integrated CI job [150753294732](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294732) passed configured Ruff checks; pip-audit reported no known vulnerabilities in the scanned Python dependencies. | Static linting is not a security scanner; dependency audits cover only known advisories in the scanned dependencies and do not comprehensively evaluate codecs or infrastructure. |
| Detection integrity under intact round trips | Integrated [AC-04 benchmark](evidence/2026-12-12-ec0ea04/ac04-benchmark-results/detection-results.json): 100/100 intact-media classifications correct across five formats. | Measures detection of AIMark's own marks, not authenticity, forgery resistance or production performance. |

On December 12, 2026, the integrated GitHub Actions workflow on Ubuntu/Python 3.12 passed all four CI jobs across the marking and Python test workflows. The regression job passed **92 unit and integration tests** and **21 legacy regression tests**, with no failures or skips. Coverage was 80.38% combined, 82.40% statement, and 72.59% branch using configured exclusions. The marking benchmark passed **5/5 corrupted-media** and **5/5 invalid-payload** rejection cases. Ruff's configured checks passed, and pip-audit reported no known vulnerabilities in scanned Python dependencies. The AC-04 benchmark achieved 100% intact-media classification accuracy; supplementary robustness detection remained 20%. See [run 49012014128](https://github.com/LVilleg/ece-30861/actions/runs/49012014128), [run 49012014078](https://github.com/LVilleg/ece-30861/actions/runs/49012014078), and [preserved artifacts](evidence/2026-12-12-ec0ea04/README.md). These are source-level CI results, not production-service results.

## 6. Watermark integrity and authenticity

On December 12, the integrated-source benchmark classified 100/100 intact cases correctly across WAV, MP3, PNG, JPEG and MP4, satisfying the 90% AC-04 project threshold within the evaluated dataset. The CI benchmark runs local implementation modules and did not test HTTP or a production service. An earlier December 5 benchmark recorded 100/100 in process and through local loopback HTTP on its earlier tested revision; that is historical evidence. The integrated supplementary robustness experiment detected 10/50 transformed marked files (20%), with 40 misses and zero processing errors. The API stores watermark records in media metadata, which can be removed during processing. These results establish a material integrity limitation but do not change the primary AC-04 score. A positive result indicates detection of a recognized marking; it is not proof of AI authorship or authenticity. A negative result is not proof of human authorship.

## 7. Residual risks and release recommendations

Before unrestricted production use, the team should prioritize the following actions:

- Replace or restrict shared legacy download state and verify isolation with concurrent, independent clients (SEC-01, SEC-09).
- Confirm HTTPS-only access, secure session handling, storage permissions and a defined media retention/deletion policy (SEC-05, SEC-06).
- Verify production upload limits, request timeouts, resource quotas, rate limits and tester outbound restrictions; test concurrent workload with non-sensitive fixtures (SEC-02, SEC-07, SEC-10).
- Review release dependency audit findings, codec versions and parser isolation; track unresolved findings and file-handle resource warnings (SEC-08, SEC-10).
- Investigate tamper-evident or authenticated marking and robust embedding; test against forgery, transformations and unmarked controls (SEC-03, SEC-04).

For a controlled course demonstration, use non-sensitive media, approved test targets and limited concurrent access. These restrictions reduce exposure but do not resolve the underlying risks. Record each open risk with an owner, disposition and verification evidence before release; no team acceptance of residual risks is implied by this draft.

## 8. Conclusion

AIMark Version 0.4's integrated source has automated evidence for input validation, upload-size enforcement, session isolation and approved tester target restriction; the tests and benchmarks passed in CI. Configured Ruff checks passed, pip-audit found no known vulnerabilities in its scanned Python dependencies, and AC-04 intact-media accuracy was 100%. However, supplementary robustness remained 20%; the previously disclosed legacy browser confidentiality risks, resource exhaustion, transport security, data retention, authentication, watermark forgery and production security controls remain unresolved or unverified. These results do not establish that the system is secure for unrestricted use, vulnerability-free, legally compliant or comprehensively assessed.

See the [final verification evidence register](final-verification-evidence.md) for the consolidated Phase 6 report references and preserved CI artifacts.
