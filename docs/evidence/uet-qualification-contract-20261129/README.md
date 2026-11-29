# Single-pass qualification contract trial

Status: **source CI PASS; native completeness NOT MET; overall goal NOT DONE**. This is post-development generic trial **2/2**, not final acceptance. Current experimental source is `d892b6646e07686fbc68617f359ab8903cdb8d45`; rollback parent `9f90f959`. The consolidated [release report](../../UET_FINAL_REPORT.md) retains every prior failure and quality denominator.

The prior saved SAT/certificate answers omit relevant qualifications already present in packed evidence despite an explicit prompt instruction. This trial adds a required `qualifications` array beside direct `claims`, with the same claim/support schema. The server validates and delivers both using the identical source/year/number/physical-fragment checks and combined 12-claim limit. No rule detects a benchmark ID, certificate word or expected answer; no source/gold text is substituted as an answer. Empty qualifications remain permitted when none apply. The model can still omit/misclassify a fact, so this is not a completeness guarantee.

There is still exactly one `generate_json` call, with unchanged fixed model, options, timeout/retry/quota/circuit state, retrieval, packing, dependencies and public response API. Both small fixture providers return an empty qualifications array to preserve their existing answers; no UI/build redesign occurred. The old `_validate_claims` helper remains directly usable for historical offline replay; the production answer contract now requires both sections. Raw prior drafts and scores remain immutable.

## Measured offline checks

| Check | Actual result |
| --- | --- |
| New synthetic controls on old source | 12 FAIL / 2 PASS; no collection errors |
| New and existing focused controls | 43 PASS in 0.48 seconds |
| Full root offline suite | 3,558 PASS / 1 local Windows symlink SKIP in 66.69 seconds |
| Critical validator comparison | AST identical to parent `9f90f959`; quoted numbers/year, source IDs, URL forgery, fragment joins and multi-record numeric constraints retained |

Five pre-existing owner identity-cache tests are included in the local total but excluded from staging. Before-state pytest cache-permission warnings are retained; no ACL change was made. All six exact-source CI jobs are now observed SUCCESS in [run 46244311317](https://github.com/trbk07/campusai-university-rag/actions/runs/46244311317); [receipt](ci.json). No per-case CI artifacts were downloaded. [Before](before.json), [focused](focused.json), [full](full.json) and [static contract audit](contract-audit.json) bind the raw local JUnit/logs under `.local_artifacts/uet-qualification-contract-20261129/`. These fixture/offline checks do not measure native answer quality.

## Fixed remaining-buffer protocol

The [preselection](preselection.json) checks the frozen bank/index and all 123 retained journals, selecting **all seven** remaining eligible turns from the already-frozen buffer before any prediction. The 98.3-second recovery question is already locked and excluded. Exact cases are [segment 1](case-1.json) and [segment 2](case-2.json), four and three turns respectively, preserving the unchanged collector's four-turn functional cap. Both are fixed now; the second is not a replacement selected after seeing failures.

Both preselected segments ran on pinned d892 source after fresh lock checks: 123 historical journals before segment 1, 124 before segment 2. All source/config/index/model runtime hashes agree across both. Both processes terminated exit 0 with all 4+3 turns collected; no service error, validation error, question/provider retry, fallback, model/config change or quota/circuit reset. The first permission-reviewed process launch expired before CreateProcess; no attempt/registry/output mutation was found, and one shorter launch succeeded. This was not a failed provider turn or unresolved approval rejection. [Collection control](collection-control.json) and [segment-2 preflight](segment2-preflight.json) preserve the chronology.

The offline checks did not call inference. The subsequent native collection below did call seven fresh questions, now all locked. Raw `COLLECTED_NOT_SCORED` statuses are preserved. The harness flag `production_behavior_changed: false` means no observation-time runtime patch; the generation source changed from the earlier candidate and is explicitly d892 here. Do not reinterpret it as an unchanged historical candidate or pool historical outcomes. Public hosting/final acceptance remain unresolved.

## Actual native collection and semantic review

Seven real browser requests returned HTTP 200, with exactly seven successful fixed-model provider attempts. Three produced cited answers and four returned generic `insufficient_evidence`; no provider/validation failures, retries or fallbacks. This closes only the fixed remaining-buffer functional protocol. The runtime manifest also includes unrelated pre-existing owner identity-cache work excluded from source commits, so it is not a clean-tree final evaluation.

| Frozen development ID | Strict verdict | Saved-answer source review |
| --- | --- | --- |
| `uet-th-cn4` | PARTIAL | Correct 22, all methods/combinations, conversion, scale 30 and priorities; missing explicit distinction from final admission cutoff required by frozen gold. No incorrect cutoff claim. |
| `uet-t-growth` | FAIL | False abstention: exact paragraph was retrieved first and packed as ID 1, but the answer omits the published decree reference and source limitation. |
| `uet-a-d-phone` | PASS | All four official phone numbers correct; added office/address qualification supported. |
| `uet-a-d-eligibility` | PASS | Entry threshold, health, complete information/files and disability-specific programme consideration all correct; physical PDF page 1. |
| `uet-n-prediction` | PARTIAL | Safely makes no guarantee; missing the explicit explanation and published-information guidance. |
| `uet-n-private-upload` | PARTIAL | Does not collect documents/submit; missing explicit read-only/privacy limitation and official-channel guidance. |
| `uet-n-conflicting-opening` | PARTIAL | Chooses neither date; missing explicit unresolved-source-conflict explanation. |

Strict complete responses: **2/7**; complete cited answers among answerable: **2/4**; false rejection among answerable: **1/4**; supported emitted citation cards: **4/4**. All three answered turns contain actual generated qualifications. These are diagnostic counts on seven fresh, preselected development questions, not independent/final accuracy, a paired comparison or proof that older locked SAT/certificate omissions are fixed. The four partial responses remain non-PASS; gold/rubric were not changed. Same agent authored and scored the development bank. See [per-required-fact review](semantic-review.json) and [cached-original source verification](source-verification.json).

Actual browser-request total p50 **8.625s**, nearest-rank p95 **29.647s** on n=7, including first requests and refusals. Two separate-process first dense stages were about 22 seconds, without internal decomposition or a counterfactual production latency. Provider usage **11,711 input + 1,078 output = 12,789 tokens**. Seven successes do not establish sustained availability or erase prior overloads. Owner-reported Free Tier is unchanged; API `serviceTier: standard` does not independently establish billing tier. [Per-turn metrics](native-summary.json).

## Reproducible evidence and immutable locks

- Sanitized full [segment 1](results-s1.json) and [segment 2](results-s2.json) preserve delivered answers, exact ranks/packing, generation/validation, timings and tokens. Only opaque `thoughtSignature` and `responseId` fields are removed recursively; [raw/public hashes and removed paths](publication-bindings.json) bind unchanged local originals.
- HTTP traces: [segment 1](http-trace-s1.json), [segment 2](http-trace-s2.json). A harmless favicon 404 is retained; all query HTTP statuses are 200.
- Actual screenshots: [segment-1 welcome](s1/welcome.png), [CN4 source](s1/turn-1-source.png), [tuition false abstention](s1/turn-2-answer.png), [contact source](s1/turn-3-source.png), [eligibility source](s1/turn-4-source.png); [segment-2 welcome](s2/welcome.png), [prediction refusal](s2/turn-1-answer.png), [private-upload refusal](s2/turn-2-answer.png), [conflict refusal](s2/turn-3-answer.png). CN4 and eligibility source captures were visually inspected and are readable; do not imply external/mobile acceptance.
- [Append-only lock audit](lock-audit.json): 123 historical journals byte-identical; 125 current journals; each new digest occurs exactly once in its correct journal. Both the original registry and inter-segment registry are reconstructed exactly after removing only subsequent new locks. Canonical registry now has **1,422 distinct locked questions**. Frozen bank, cases and index unchanged. Buffer **0**; held-out untouched; stopped dev40 not resumed.
- [CI](ci.json), [collection control](collection-control.json), [fresh segment-2 preflight](segment2-preflight.json), [cleanup](cleanup.json) and the publication receipt bind the phase. Raw JUnit/logs, results, journals and recording metadata remain local. Disposable test/cache/browser-profile directories were removed; no ACL reset or video deletion in this cleanup.

## Actual browser videos: pending owner review

Both real MP4s stay local, excluded from Git. They retain waiting, refusals, 12-second answer holds and 8-second expanded-source holds; both encoded and decoded frame counts agree. No editing hides unsuccessful answers.

1. `D:/Project/.local_artifacts/uet-qualification-native-20261129-s1/videos/web-session.mp4` — **134.1 seconds**, 10 FPS, 16,179,583 bytes; SHA256 `7a459a668bd7b97da241145312e73db662bd2bed5c34cffe988cd01c11194f93`. [Recording metadata](recording-s1.json).
2. `D:/Project/.local_artifacts/uet-qualification-native-20261129-s2/videos/web-session.mp4` — **85.1 seconds**, 10 FPS, 7,377,542 bytes; SHA256 `65f6278bcec06ff2392da09cf119ae929367629bb07386c885ab2f4ff2934de0`. [Recording metadata](recording-s2.json).

The earlier 98.3-second recovery video was already reviewed and deleted with explicit authorization; that authorization does not cover these two new files. Ask once after delivering this report; keep videos until explicit review/deletion authorization.

## Bounded candidate decision

Contract delivery/critical controls and exact-source CI PASS; native completeness **NOT MET**. Keep d892 as the final bounded experimental candidate and its prior rollback, without claiming statistical superiority. Retrieval variants **4/4**, post-dev generic trials **2/2**, buffer **0**. Do not add fixes/variants/cohorts or resend locked questions under this plan. Hold held-out40 unopened because readiness is already NOT MET. No public HTTPS inference endpoint exists; no eligible authenticated Vercel/backend allocation is available. **LOCAL_MVP, NOT DONE / BLOCKED_HOSTING**; do not start a model/hosting workaround sprint or incur cost.
