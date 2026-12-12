# Phase 6 · AIMark known limitations and deviations

**Course:** ECE 30861 — Software Engineering  
**System:** AIMark, Version 0.4  
**Assessment date:** December 12, 2026
**Baseline:** Phase 2 common specification; Phase 5 disclosed limitations; Phase 6 benchmark and verification evidence.  
**Integrated source tested:** AIMark Version 0.4, `main`, commit [`ec0ea04b59b5cf1a0b39fbf0973b73155c533768`](https://github.com/LVilleg/ece-30861/commit/ec0ea04b59b5cf1a0b39fbf0973b73155c533768).
**Release status:** Integrated-source validation passed; production deployment and qualitative acceptance remain unverified.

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
| LIM-01 | Direct navigation to intermediate browser pages may bypass expected workflow state. | Legacy UI usability and workflow integrity | Medium | Previously reported, Phase 5 §7.2. The integrated legacy regression test `WebTests.test_navigation_and_result_links` passed; closure of the specific bypass concern is not established by that test alone. | Restart at the root and follow the intended workflow. | Phase 6: enforce prerequisite state on each route and test direct navigation without valid state. |
| LIM-02 | The legacy browser's most recent watermarked upload was stored in global `temp_file` and `original_name` variables; concurrent users could interfere with one another's downloads. | Legacy UI confidentiality, result integrity, concurrent use | High | Previously reported, Phase 5 §7.2; SEC-01. API session-isolation tests are not evidence that this browser issue is fixed. | Use only non-sensitive test files in a controlled single-user environment; avoid public concurrent use of the affected workflow. | Before unrestricted release: replace shared state with per-user or per-job storage, or disable the affected workflow; verify with two independent clients. |
| LIM-03 | Legacy audio marks may be audible and image/video marks visible, conflicting with the intended unobtrusive watermarking design. The API's metadata-only approach is different and does not itself demonstrate the original human-detectable testing criterion. | REQ-01–03 / AC-01–03 | High | Previously reported, Phase 5 §§7.1–7.2; partially verified in [RTM](requirements-matrix.md). | Select the documented workflow appropriate to the test objective; do not promise imperceptibility or human-readable marks across both interfaces. | Phase 6: document the actual marking method per interface, obtain inspection evidence, and record any approved changes to the original criteria. |
| LIM-04 | The earlier fixed-size legacy visual watermark may obscure a substantial portion of small images or videos. | REQ-02–03 / AC-02–03 | Medium | Previously reported, Phase 5 §7.2. Small-image regression tests do not quantify visual quality or confirm that this design issue is resolved. | Prefer higher-resolution media when using the legacy workflow. | Phase 6 or follow-up: test small and boundary resolutions, adapt watermark size, and agree on supported minimum dimensions. |
| LIM-05 | API metadata marks may disappear during ordinary editing or transcoding. | REQ-01–04; detection reliability; REG-01; SEC-04 | High | Confirmed again in the December 12 integrated-source robustness experiment: 10/50 marked files retained detectable marks, 40 were missed, with zero processing errors. The December 5 experiment is retained as historical evidence. | Preserve original marked files and avoid relying on a negative result after transformation. Recheck detection after editing. | Follow-up: evaluate more persistent marking techniques and independent transformation tests, including transformed unmarked controls. |
| LIM-06 | Detection does not authenticate origin or prove AI authorship. A recognizable mark could potentially be copied or forged; absence of a mark is not proof of human authorship. | REQ-04; REG-02; SEC-03 | High | Scope limitation / unverified forgery resistance. The benchmark tests mark presence, not cryptographic authenticity or forensic attribution. | Treat results as presence or absence of a recognized mark only; obtain independent provenance evidence for consequential decisions. | Follow-up: evaluate authenticated provenance, key management and forged/copied-mark test cases; use qualified detection-result wording. |
| LIM-07 | Detection accuracy was measured on a small paired dataset containing mostly synthetic sources (45 of 50 originals). Field accuracy and generalization to independently produced media are not established. | REQ-04 / AC-04; REG-05 | Medium | Confirmed benchmark scope. The same 100 cases were repeated locally and over loopback HTTP; these are not 200 independent samples. | Reproduce the documented benchmark; do not extrapolate 100% accuracy to arbitrary media or other watermark implementations. | Follow-up: expand independent speech, music, camera media, encoders, unrelated metadata and realistic transformations. |
| LIM-08 | Separate marking of the video audio track and the combined maximum video boundary have not been demonstrated. | REQ-03 / AC-03 | High | Partially verified. The integrated marking benchmark passed the individual exactly-30-second, under-0.5-second, 144p, 4K, 60-fps, short-4K-at-60-fps, and video-with-audio cases. A decoded audio track was preserved, but separate audio-track watermarking was not established. The combined 30-second 4K60 stress case was not tested. | Use known tested MP4 cases; do not infer separate audio-track marking or combined-boundary support. | Determine whether separate audio-track marking is required; run the combined stress case if required and document its result. |
| LIM-09 | Manual human-detectability inspection and full qualitative criteria for AC-01 through AC-03 remain incomplete for the evaluated API. | REQ-01–03 / AC-01–03 | Medium | Integrated automation passed: AC-01 20/20, AC-02 21/21, AC-03 17/17 positive cases, with all benchmark rejection cases passed. The API uses metadata marks; automated detection and decoded-content preservation do not prove an audible, visible or human-readable mark. A 1024×1024 PNG passed. | Keep automated results distinct from human inspection and the legacy browser workflow. | Obtain and record manual inspection evidence or a documented pod decision; preserve the original criteria unless the pod formally changes them. |
| LIM-10 | Common HTTP interface behavior and watermark interoperability are distinct. Local cross-team tests do not prove independent detectors can recognize one another's marks. | REQ-01–04; REG-04; shared API contract | High | Partially verified. Cross-team and companion-profile tests pass locally; Phase 5 noted static/dynamic payload ambiguity. Final pod contract conformance and independent cross-detection are not established. | Use the agreed API contract, profile and matching detector; record incompatible targets as failures rather than silently changing the suite. | Phase 6: compare final OpenAPI with the approved pod contract, including generator/payload and authentication fields; run cross-team deployment tests and, where required, cross-detector tests. |
| LIM-11 | Size checks limit some requests, but sustained concurrent uploads, CPU/memory/storage exhaustion and malicious codec inputs have not been comprehensively tested. | Service availability; SEC-02, SEC-10 | High | Partially verified. Actual-byte upload limit, oversized-request and invalid-media tests passed; load testing and fuzzing are not established. | Use modest, valid test media; avoid excessive concurrency or sensitive production workloads. | Before unrestricted release: verify quotas, timeouts, rate limits, resource caps and parser isolation; test sustained load and malformed inputs in a controlled environment. |
| LIM-12 | Production HTTPS enforcement and media retention/deletion policy have not been verified. | Media confidentiality; SEC-05, SEC-06 | High | Unverified. Earlier deployment records included HTTP URLs; prior review identified SQLite job storage. Current transport and retention settings have not been independently inspected. | Do not upload private or confidential media until secure transport, access control and retention are confirmed. | Before unrestricted release: confirm HTTPS-only access, storage permissions, retention/deletion behavior and operational cleanup. |
| LIM-13 | API authorization and tester outbound-network protections are only partially established. | Job/session confidentiality; SEC-07, SEC-09 | High | Partially verified. Session isolation, unknown-session rejection and approved-target tests pass locally. Anonymous access, redirect handling and production egress controls require further review. | Use controlled test targets and non-sensitive media; keep the tester allowlist restricted. | Before unrestricted release: verify authorization across job/session paths, redirect behavior and network egress controls; retest in deployed configuration. |
| LIM-14 | Dependency and runtime maintenance risks remain despite current scoped static checks. | Maintainability, security and availability; SEC-08 | Medium | Integrated CI on `ec0ea04b59b5cf1a0b39fbf0973b73155c533768` passed configured Ruff checks; pip-audit reported no known vulnerabilities in scanned Python dependencies. These checks do not comprehensively cover binary codecs, unknown vulnerabilities or infrastructure. Historical local tests emitted Starlette deprecation and unclosed-file ResourceWarning messages; current CI passing does not establish those warnings are resolved. | Use documented Python/dependency versions and monitor warnings; do not interpret a clean audit as vulnerability-free status. | Review codec dependencies and runtime warnings; maintain dependency monitoring and record any future advisories. |
| LIM-15 | Automatic marking of every output from a real AI provider, text marking and broader provider disclosure obligations have not been established. | Regulatory integration scope; REG-03, REG-07 | High for provider integration; text/disclosure outside evaluated scope | Scope limitation. AIMark evaluates uploaded audio/image/video files; no end-to-end provider output integration or text marking is demonstrated. | Describe AIMark as a prototype component, not a complete provider compliance solution. | Follow-up: integrate into a controlled generator workflow and verify output coverage, failure handling and applicable additional obligations. |
| LIM-16 | Production deployment verification and release operational controls remain outstanding. | REQ-01–04; REG-08; release assurance | High | Integrated-source validation is verified on `main` commit `ec0ea04b59b5cf1a0b39fbf0973b73155c533768`; marking, AC-04, regression, coverage and static-analysis artifacts are preserved. No production service or deployed build was tested by these CI runs; deployment identity, transport, retention and production security controls remain unverified. | Treat CI results as source-level evidence only; do not imply production verification. | Record deployment URL/build identity and verify operational and security controls on the actual deployment before release. |

Proposed targets are recommendations for team review, not claims of completed work or assigned owners. If an item is closed before submission, update its status with the actual commit, test result or deployment evidence; retain the identifier for traceability.

## 3. Acceptance criteria and specification deviations

| Criterion | Current evidence | Remaining deviation or verification gap |
|---|---|---|
| AC-01 (audio) | **Automated PASS:** 20/20 positive checks and 4/4 rejection checks; 100% detection in integrated-source CI. | **Full acceptance PARTIAL:** manual human-detectability remains unverified. |
| AC-02 (image) | **Automated PASS:** 21/21 positive checks and 4/4 rejection checks; includes 1024×1024 PNG. | **Full acceptance PARTIAL:** human-visible inspection and wider representativeness remain unverified. |
| AC-03 (video) | **Automated PASS:** 17/17 positive checks and 2/2 rejection checks; all seven individual boundary cases passed. | **Full acceptance PARTIAL:** human-readable mark and separate audio-track watermarking unverified; combined 30-second 4K60 case untested. |
| AC-04 (detection) | **PASS (scoped):** 100/100 classifications correct across five formats, above the 90% project threshold. | Transformation robustness remains 20%; field generalization and interoperability are unverified. |

AC-01–03 remain partially verified against the original specification. The controlled AC-04 quantitative threshold was met; this resolves the earlier Phase 5 lack of benchmark evidence within that scope, but does not resolve the broader robustness and authenticity limitations. See the [requirements traceability matrix](requirements-matrix.md) for the detailed evidence mapping. Do not revise original acceptance criteria without the pod's documented agreement.

## 4. Quantitative evidence and interpretation

| Evidence | Observed result | Scope |
|---|---|---|
| Integrated AC-01–03 marking benchmark, December 12 | 58/58 positive cases passed; 10/10 rejection cases passed; 100% detection | Local Version 0.4 implementation modules in GitHub Actions Ubuntu/Python 3.12; not deployed-service or manual inspection. |
| Integrated AC-04 benchmark, December 12 | 100/100 correct; 50 TP, 50 TN, 0 FP, 0 FN, 0 errors | Local implementation modules; five formats; threshold 90%. |
| Integrated robustness experiment, December 12 | 10/50 retained detectable marks (20%); 40 missed; 0 processing errors | Supplementary transformations, excluded from AC-04 threshold; no transformed negative controls. |
| Integrated regression, December 12 | 92/92 unit/integration tests and 21/21 legacy tests passed; 0 failures or skips | Suites overlap; do not sum and describe as unique tests. GitHub Actions Ubuntu/Python 3.12. |
| Integrated coverage, December 12 | 80% reported branch coverage | Configured exclusions; report is from the combined test run. |
| Integrated static analysis, December 12 | Ruff configured checks passed; pip-audit found no known vulnerabilities | Limited tool/dependency scope; not evidence that the system is vulnerability-free. |
| Historical local/HTTP detection results, December 5 | 100/100 correct in each interface run | Earlier tested commit `5723ecaa623541fb26ab6d9fe3b0538deb7a5f6f`; preserve as historical, not integrated-source evidence. |

The December 12 integrated-source workflows tested `main` commit `ec0ea04b59b5cf1a0b39fbf0973b73155c533768`. Historical December 5 evidence used `5723ecaa623541fb26ab6d9fe3b0538deb7a5f6f`, based on `restructure` commit `1c9f42c5f86b43cbfd334d6055cd200b1bd3994b`; these historical IDs are retained without implying current branch status. CI does not establish production latency or capacity, absence of vulnerabilities, universal AI detection accuracy, or full regulatory compliance.

## 5. Release recommendations and remaining checks

Before submission, record the following evidence and decisions for the exact candidate that the team intends to release:

- [x] Record integrated-source branch, tested commit SHA and successful GitHub Actions runs; inspect and preserve the collected artifacts.
- [ ] Verify deployed system URL, deployed build identity, health endpoint and current OpenAPI contract; run the documented system tester against a team-controlled deployment.
- [x] Run integrated-source regression and AC-04 benchmark checks; preserve their CI artifacts. The CI evidence is not deployed-service evidence.
- [ ] Verify browser download isolation or restrict the affected workflow; confirm HTTPS, access controls, storage policy and tester target configuration before unrestricted use.
- [ ] Complete or formally disposition original AC-01–03 manual acceptance and remaining separate-audio/combined-boundary gaps; retain the disclosed pod contract and interoperability limitations.
- [x] Review the integrated Ruff and pip-audit outputs; they passed as configured / reported no known Python dependency vulnerabilities. This does not resolve other security risks or runtime warnings.
- [ ] Review all residual limitations with the team. Record release decision and any accepted risks; do not treat an untested item as closed.

**Release evidence still required:** deployed URL and build identity; deployment verification report; team-reviewed residual-risk decision. These have deliberately not been invented.

## 6. Related engineering artifacts

- Phase 2 common specification, §§3–5, and Phase 5 submission, §§6.2 and 7.1–7.2 (course submission records).
- [Detection benchmark methodology](detection-benchmark.md), [local evidence](detection-results.json), and [HTTP evidence](detection-http-results.json).
- [Requirements traceability matrix](requirements-matrix.md).
- [Cybersecurity case](cybersecurity-case.md).
- [Regulatory compliance case](regulatory-compliance-case.md).
- [Final verification evidence register](final-verification-evidence.md).

The Phase 6 document links resolve once their respective documentation contributions are integrated into the same branch.

## 7. Conclusion

AIMark's integrated source passed the automated AC-01–03 marking benchmark, AC-04 accuracy benchmark, regression suites and configured static checks. All individual video boundary cases listed in the benchmark and the 1024×1024 PNG passed; manual human-detectability/readability remains unverified, the separate video audio-track mark is not demonstrated, and the combined maximum video case is untested. The strongest measured technical limitation remains 20% detection after the tested transformations. Previously reported browser confidentiality risks and production verification obligations remain open. Present this as an engineering prototype with scoped evidence, not as a security-certified service or a fully compliant AI-provider solution.
