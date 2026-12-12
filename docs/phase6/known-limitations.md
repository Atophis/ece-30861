# Phase 6 · AIMark known limitations and deviations

**Course:** ECE 30861 — Software Engineering  
**System:** AIMark, Version 0.4  
**Assessment date:** December 9, 2026  
**Baseline:** Phase 2 common specification; Phase 5 disclosed limitations; Phase 6 benchmark and verification evidence.  
**Release status:** Candidate assessment; final integrated revision and deployed configuration require confirmation.

## 1. Purpose and scope

This document records known limitations, deviations from the original pod specification, and outstanding verification obligations for AIMark. The system supports marking and detection of WAV, MP3, PNG, JPEG and MP4 files through the evaluated Version 0.4 API. The legacy browser workflow uses a different marking implementation and must be assessed separately. This document does not assume that a successful test run proves the absence of defects or that a proposed mitigation has been implemented.

The original Phase 5 limitation identifiers (LIM-01 through LIM-04) are retained. New identifiers describe Phase 6 findings and outstanding risks. Severity represents the estimated consequence if the issue applies to the intended release: **High** denotes serious confidentiality, integrity, availability, or requirement impact; **Medium** denotes a meaningful but more limited impact; **Low** denotes a minor issue. A scope limitation is not necessarily a defect. Ratings are provisional engineering judgments, not measured incident frequencies.

Status definitions:

- **Confirmed:** demonstrated by the recorded experiment or observed implementation behavior within its stated scope.
- **Previously reported:** disclosed in an earlier phase; closure has not been verified on the final release.
- **Partially verified:** evidence supports some behavior, but an acceptance condition or security control remains unverified.
- **Unverified:** evidence is insufficient to establish either successful mitigation or a present defect on the final release.
- **Scope limitation:** functionality or assurance is outside the evaluated project scope.

## 2. Known limitations register

| ID | Limitation or deviation | Affects | Severity | Evidence / status | Workaround for podmates or users | Proposed resolution / target |
|---|---|---|---|---|---|---|
| LIM-01 | Direct navigation to intermediate browser pages may bypass expected workflow state. | Legacy UI usability and workflow integrity | Medium | Previously reported, Phase 5 §7.2. Navigation tests pass in the candidate regression run; closure of this specific defect is not established. | Restart at the root and follow the intended workflow. | Phase 6: enforce prerequisite state on each route and test direct navigation without valid state. |
| LIM-02 | The legacy browser's most recent watermarked upload was stored in global `temp_file` and `original_name` variables; concurrent users could interfere with one another's downloads. | Legacy UI confidentiality, result integrity, concurrent use | High | Previously reported, Phase 5 §7.2; SEC-01. API session-isolation tests are not evidence that this browser issue is fixed. | Use only non-sensitive test files in a controlled single-user environment; avoid public concurrent use of the affected workflow. | Before unrestricted release: replace shared state with per-user or per-job storage, or disable the affected workflow; verify with two independent clients. |
| LIM-03 | Legacy audio marks may be audible and image/video marks visible, conflicting with the intended unobtrusive watermarking design. The API's metadata-only approach is different and does not itself demonstrate the original human-detectable testing criterion. | REQ-01–03 / AC-01–03 | High | Previously reported, Phase 5 §§7.1–7.2; partially verified in [RTM](requirements-matrix.md). | Select the documented workflow appropriate to the test objective; do not promise imperceptibility or human-readable marks across both interfaces. | Phase 6: document the actual marking method per interface, obtain inspection evidence, and record any approved changes to the original criteria. |
| LIM-04 | The earlier fixed-size legacy visual watermark may obscure a substantial portion of small images or videos. | REQ-02–03 / AC-02–03 | Medium | Previously reported, Phase 5 §7.2. Small-image regression tests do not quantify visual quality or confirm that this design issue is resolved. | Prefer higher-resolution media when using the legacy workflow. | Phase 6 or follow-up: test small and boundary resolutions, adapt watermark size, and agree on supported minimum dimensions. |
| LIM-05 | API metadata marks may disappear during ordinary editing or transcoding. | REQ-01–04; detection reliability; REG-01; SEC-04 | High | Confirmed in the December 5 robustness experiment: 10/50 marked files retained detectable marks, 40 were missed. | Preserve original marked files and avoid relying on a negative result after transformation. Recheck detection after editing. | Follow-up: evaluate more persistent marking techniques and independent transformation tests, including transformed unmarked controls. |
| LIM-06 | Detection does not authenticate origin or prove AI authorship. A recognizable mark could potentially be copied or forged; absence of a mark is not proof of human authorship. | REQ-04; REG-02; SEC-03 | High | Scope limitation / unverified forgery resistance. The benchmark tests mark presence, not cryptographic authenticity or forensic attribution. | Treat results as presence or absence of a recognized mark only; obtain independent provenance evidence for consequential decisions. | Follow-up: evaluate authenticated provenance, key management and forged/copied-mark test cases; use qualified detection-result wording. |
| LIM-07 | Detection accuracy was measured on a small paired dataset containing mostly synthetic sources (45 of 50 originals). Field accuracy and generalization to independently produced media are not established. | REQ-04 / AC-04; REG-05 | Medium | Confirmed benchmark scope. The same 100 cases were repeated locally and over loopback HTTP; these are not 200 independent samples. | Reproduce the documented benchmark; do not extrapolate 100% accuracy to arbitrary media or other watermark implementations. | Follow-up: expand independent speech, music, camera media, encoders, unrelated metadata and realistic transformations. |
| LIM-08 | Full video acceptance boundaries and separate marking of the video audio track have not been demonstrated. | REQ-03 / AC-03 | High | Partially verified. Playback and intact MP4 detection pass on tested inputs; Phase 5 reported the audio-track gap. Evidence for 30 s, under 0.5 s, 144p, 4K and 60 fps conditions is incomplete. | Use known supported MP4 fixtures and avoid assuming all specified boundaries or audio-track marking are satisfied. | Phase 6: run explicit boundary tests and record the audio-track behavior or agreed specification deviation. |
| LIM-09 | Manual human-detectability inspection and full quality criteria for AC-01 through AC-03 are incomplete for the evaluated API. Original image minimum-dimension assumptions also need reconciliation. | REQ-01–03 / AC-01–03 | Medium | Partially verified. Automated format, playback and round-trip tests passed; they do not substitute for the original manual evaluation. | Separate API and browser results; use documented fixtures and record any manual observations explicitly. | Phase 6: obtain inspection evidence or approved pod revisions; define and test image size and media quality boundaries. |
| LIM-10 | Common HTTP interface behavior and watermark interoperability are distinct. Local cross-team tests do not prove independent detectors can recognize one another's marks. | REQ-01–04; REG-04; shared API contract | High | Partially verified. Cross-team and companion-profile tests pass locally; Phase 5 noted static/dynamic payload ambiguity. Final pod contract conformance and independent cross-detection are not established. | Use the agreed API contract, profile and matching detector; record incompatible targets as failures rather than silently changing the suite. | Phase 6: compare final OpenAPI with the approved pod contract, including generator/payload and authentication fields; run cross-team deployment tests and, where required, cross-detector tests. |
| LIM-11 | Size checks limit some requests, but sustained concurrent uploads, CPU/memory/storage exhaustion and malicious codec inputs have not been comprehensively tested. | Service availability; SEC-02, SEC-10 | High | Partially verified. Actual-byte upload limit, oversized-request and invalid-media tests passed; load testing and fuzzing are not established. | Use modest, valid test media; avoid excessive concurrency or sensitive production workloads. | Before unrestricted release: verify quotas, timeouts, rate limits, resource caps and parser isolation; test sustained load and malformed inputs in a controlled environment. |
| LIM-12 | Production HTTPS enforcement and media retention/deletion policy have not been verified. | Media confidentiality; SEC-05, SEC-06 | High | Unverified. Earlier deployment records included HTTP URLs; prior review identified SQLite job storage. Current transport and retention settings have not been independently inspected. | Do not upload private or confidential media until secure transport, access control and retention are confirmed. | Before unrestricted release: confirm HTTPS-only access, storage permissions, retention/deletion behavior and operational cleanup. |
| LIM-13 | API authorization and tester outbound-network protections are only partially established. | Job/session confidentiality; SEC-07, SEC-09 | High | Partially verified. Session isolation, unknown-session rejection and approved-target tests pass locally. Anonymous access, redirect handling and production egress controls require further review. | Use controlled test targets and non-sensitive media; keep the tester allowlist restricted. | Before unrestricted release: verify authorization across job/session paths, redirect behavior and network egress controls; retest in deployed configuration. |
| LIM-14 | Dependency and runtime maintenance risks remain. | Maintainability, security and availability; SEC-08 | Medium | Partially verified. CI includes Ruff and pip-audit; exact final audit report has not been inspected here. December 9 local tests emitted Starlette deprecation and unclosed-file ResourceWarning messages despite passing. | Use documented Python/dependency versions and monitor warnings; review the CI audit artifact before release. | Phase 6: inspect audit findings, investigate file cleanup and dependency compatibility, and record unresolved advisories. Follow-up: review bundled codec dependencies as well as Python packages. |
| LIM-15 | Automatic marking of every output from a real AI provider, text marking and broader provider disclosure obligations have not been established. | Regulatory integration scope; REG-03, REG-07 | High for provider integration; text/disclosure outside evaluated scope | Scope limitation. AIMark evaluates uploaded audio/image/video files; no end-to-end provider output integration or text marking is demonstrated. | Describe AIMark as a prototype component, not a complete provider compliance solution. | Follow-up: integrate into a controlled generator workflow and verify output coverage, failure handling and applicable additional obligations. |
| LIM-16 | Final integrated build, release evidence and production deployment have not yet been verified together. | REQ-01–04; REG-08; release assurance | High | Unverified. CI upgrade was reported green and artifacts collected; the final integrated release SHA and production test report are not available in this assessment. | Use the specific tested revisions and distinguish historical results from final release evidence. | Phase 6: merge reviewed contributions, identify final SHA/tag, rerun CI and deployed contract/benchmark tests, and link results. |

Proposed targets are recommendations for team review, not claims of completed work or assigned owners. If an item is closed before submission, update its status with the actual commit, test result or deployment evidence; retain the identifier for traceability.

## 3. Acceptance criteria and specification deviations

| Criterion | Current evidence | Remaining deviation or verification gap |
|---|---|---|
| AC-01 (audio) | WAV/MP3 marking, detection and audio regression tests passed on evaluated inputs. | Human-detectable manual inspection and broader quality assessment remain incomplete for the API. |
| AC-02 (image) | PNG/JPEG marking, displayability and image regression evidence. | Human-visible inspection, original size assumptions and small-image visual quality remain unresolved. |
| AC-03 (video) | Playable tested MP4 outputs and 10/10 marked MP4 detections per benchmark run. | Human-readable mark, full video boundaries and separate audio-track marking not established. |
| AC-04 (detection) | 100/100 correct on the paired dataset in each of two runs, exceeding the original 90% threshold. | Scoped pass only. Real-world generalization, transformed-media survival and independent watermark interoperability are not established. |

AC-01–03 remain partially verified against the original specification. The controlled AC-04 quantitative threshold was met; this resolves the earlier Phase 5 lack of benchmark evidence within that scope, but does not resolve the broader robustness and authenticity limitations. See the [requirements traceability matrix](requirements-matrix.md) for the detailed evidence mapping. Do not revise original acceptance criteria without the pod's documented agreement.

## 4. Quantitative evidence and interpretation

| Evidence | Observed result | Scope |
|---|---|---|
| [Local detection benchmark](detection-results.json), December 5 | 100/100 correct; 50 TP, 50 TN, 0 FP, 0 FN, 0 processing errors | Intact API marks; five required formats. |
| [HTTP detection benchmark](detection-http-results.json), December 5 | 100/100 correct; 50 TP, 50 TN, 0 FP, 0 FN, 0 processing errors | Same paired dataset via a temporary loopback HTTP service, not production. |
| [Separate robustness experiment](detection-benchmark.md), December 5 | 10/50 retained detectable marks (20%); 40 missed | Previously marked files after selected transformations; no transformed negative controls. |
| Local regression suite, December 9 | 86/86 tests passed in 34.485 s | Windows/Python 3.13 candidate checkout; includes the seven benchmark unit tests, legacy, API and cross-team tests. |
| [CI workflow](../../.github/workflows/python-tests.yml), December 9 | Green run and artifact collection reported by contributor | CI upgrade branch; final release SHA, run URL, coverage percentage and audit contents require insertion from actual evidence. |

The December 5 benchmark report identifies the tested checkout as `5723ecaa623541fb26ab6d9fe3b0538deb7a5f6f`, based on `restructure` commit `1c9f42c5f86b43cbfd334d6055cd200b1bd3994b`. These historical identifiers are not necessarily the final integrated release. The benchmark does not establish production latency or capacity, absence of vulnerabilities, universal AI detection accuracy, or full regulatory compliance.

## 5. Release recommendations and remaining checks

Before submission, record the following evidence and decisions for the exact candidate that the team intends to release:

- [ ] Record final integration branch, commit SHA or tag, and successful GitHub Actions run URL; inspect all collected artifacts.
- [ ] Verify deployed system URL, deployed build identity, health endpoint and current OpenAPI contract; run the documented system tester against a team-controlled deployment.
- [ ] Repeat regression and AC-04 benchmark checks on the integrated release; preserve distinct local and deployed reports and any failures.
- [ ] Verify browser download isolation or restrict the affected workflow; confirm HTTPS, access controls, storage policy and tester target configuration before unrestricted use.
- [ ] Resolve or explicitly disclose the original AC-01–03 manual and boundary gaps, final pod contract deviations and remaining interoperability limitations.
- [ ] Review the dependency audit, remaining high-priority security findings and unresolved runtime warnings; assign owners or record deferred work.
- [ ] Review all residual limitations with the team. Record release decision and any accepted risks; do not treat an untested item as closed.

**Release evidence to complete:** final release SHA/tag; deployed URL and build identity; CI run URL; deployed test report; team-reviewed residual-risk decision. These have deliberately not been invented.

## 6. Related engineering artifacts

- Phase 2 common specification, §§3–5, and Phase 5 submission, §§6.2 and 7.1–7.2 (course submission records).
- [Detection benchmark methodology](detection-benchmark.md), [local evidence](detection-results.json), and [HTTP evidence](detection-http-results.json).
- [Requirements traceability matrix](requirements-matrix.md).
- [Cybersecurity case](cybersecurity-case.md).
- [Regulatory compliance case](regulatory-compliance-case.md).

The Phase 6 document links resolve once their respective documentation contributions are integrated into the same branch.

## 7. Conclusion

AIMark demonstrates core machine-readable marking and detection for the five required media formats within the evaluated scope, and the recorded controlled AC-04 benchmark meets its numerical acceptance threshold. The most significant experimentally demonstrated limitation is poor survival of the API metadata marks after the tested transformations. Previously reported browser confidentiality issues, remaining acceptance and interface gaps, and unverified deployment protections must be resolved or explicitly disclosed. The project should be presented as an evaluated engineering prototype with documented limitations, not as a security-certified service or a fully compliant AI-provider solution.
