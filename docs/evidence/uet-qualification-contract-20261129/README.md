# Single-pass qualification contract trial

Status: **locally verified contract; semantic effect and source CI pending**. This is post-development generic trial **2/2**, not final acceptance. The consolidated [release report](../../UET_FINAL_REPORT.md) retains all prior native failures and quality denominators.

The prior saved SAT/certificate answers omit relevant qualifications already present in packed evidence despite an explicit prompt instruction. This trial adds a required `qualifications` array beside direct `claims`, with the same claim/support schema. The server validates and delivers both using the identical source/year/number/physical-fragment checks and combined 12-claim limit. No rule detects a benchmark ID, certificate word or expected answer; no source/gold text is substituted as an answer. Empty qualifications remain permitted when none apply. The model can still omit/misclassify a fact, so this is not a completeness guarantee.

There is still exactly one `generate_json` call, with unchanged fixed model, options, timeout/retry/quota/circuit state, retrieval, packing, dependencies and public response API. Both small fixture providers return an empty qualifications array to preserve their existing answers; no UI/build redesign occurred. The old `_validate_claims` helper remains directly usable for historical offline replay; the production answer contract now requires both sections. Raw prior drafts and scores remain immutable.

## Measured offline checks

| Check | Actual result |
| --- | --- |
| New synthetic controls on old source | 12 FAIL / 2 PASS; no collection errors |
| New and existing focused controls | 43 PASS in 0.48 seconds |
| Full root offline suite | 3,558 PASS / 1 local Windows symlink SKIP in 66.69 seconds |
| Critical validator comparison | AST identical to parent `9f90f959`; quoted numbers/year, source IDs, URL forgery, fragment joins and multi-record numeric constraints retained |

Five pre-existing owner identity-cache tests are included in the local total but excluded from staging. Before-state pytest cache-permission warnings are retained; no ACL change was made. Source-commit CI is not yet observed. [Before](before.json), [focused](focused.json), [full](full.json) and [static contract audit](contract-audit.json) bind the raw local JUnit/logs under `.local_artifacts/uet-qualification-contract-20261129/`. These fixture/offline checks do not measure native answer quality.

## Fixed remaining-buffer protocol

The [preselection](preselection.json) checks the frozen bank/index and all 123 retained journals, selecting **all seven** remaining eligible turns from the already-frozen buffer before any prediction. The 98.3-second recovery question is already locked and excluded. Exact cases are [segment 1](case-1.json) and [segment 2](case-2.json), four and three turns respectively, preserving the unchanged collector's four-turn functional cap. Both are fixed now; the second is not a replacement selected after seeing failures.

Before generation, pin the candidate source commit and recheck locks immediately before each segment. The same source/config/index/model must serve both segments. Stop the entire check on the first service failure; unattempted suffixes stay NOT_RUN. Keep validation failures, actual provider attempts, token/timing data, every reserved question lock, real browser videos/screenshots/trace and semantic source review. No retries/fallback, stopped-dev40 continuation, paired A/B claim, held-out request or extra cohort. Even a rejected trial consumes the final generic allowance. No third generic trial or fifth retrieval variant is authorized.

No fresh native question has been sent by these offline checks. Record actual terminal collection/CI results separately; do not rewrite preselection or turn a synthetic PASS into an inference/accuracy claim. Public hosting and final held-out acceptance remain unresolved.
