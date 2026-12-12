# Preserved integrated-release CI artifacts

These folders preserve selected files from the downloaded GitHub Actions artifacts for the December 12, 2026 integrated-source verification of AIMark Version 0.4. Retained files are unchanged; generated HTML coverage output was omitted to keep the documentation diff focused. They are kept separate from historical local reports in `docs/phase6/`.

**Tested branch and commit:** `main`, `ec0ea04b59b5cf1a0b39fbf0973b73155c533768`
**Environment:** GitHub Actions, Ubuntu, Python 3.12.16.
**Important scope:** CI exercised the integrated source checkout and local implementation modules; it did not test a production deployment.

| Original artifact | Artifact ID | Workflow run and job | Contents | SHA-256 digest published by GitHub |
|---|---:|---|---|---|
| `ac01-ac03-benchmark-results` | 16632592903 | [Run 49012014128](https://github.com/LVilleg/ece-30861/actions/runs/49012014128), [job 150753295601](https://github.com/LVilleg/ece-30861/actions/runs/49012014128/job/150753295601) | `marking-results.json`, `marking-benchmark.log` | `8fabad00a7b73ea9d66e329f002dc6204f39f74e1e6176d46a408d4be4521839` |
| `ac04-benchmark-results` | 16632303381 | [Run 49012014078](https://github.com/LVilleg/ece-30861/actions/runs/49012014078), [job 150753294392](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294392) | `detection-results.json`, `benchmark.log` | `f43510832c918e0ae796a0b149099e6eb166fdac55e9f7cde284a76927b97dc0` |
| `regression-and-coverage` | 16632198842 | [Run 49012014078](https://github.com/LVilleg/ece-30861/actions/runs/49012014078), [job 150753294615](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294615) | Unit-test and legacy logs/summary; coverage text and JSON | `5fc7a0de937744d37310ff1c99eeb4f3d5dc70cfdb5dead471f20a00153aff52` |
| `static-analysis-results` | 16633096045 | [Run 49012014078](https://github.com/LVilleg/ece-30861/actions/runs/49012014078), [job 150753294732](https://github.com/LVilleg/ece-30861/actions/runs/49012014078/job/150753294732) | `ruff.txt`, `dependency-audit.json` | `2bdf2aa3a395c020a66f9011167349c28f6f5885e32eb2f87bedb120617354d8` |

GitHub reported the artifacts as unexpired with an expiration date of March 12, 2027. The preserved folders mirror the original artifact names. The digests identify the original GitHub artifact archives (including generated coverage HTML not retained here); they are not digests of the reduced folders or individual files. No historical benchmark JSON was overwritten.

Refer to [final verification evidence](../../final-verification-evidence.md) for interpreted outcomes, test IDs, reproduction steps and limitations.
