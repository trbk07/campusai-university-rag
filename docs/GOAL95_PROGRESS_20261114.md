# CampusAI goal progress ? 14 November 2026

Status: active, not achieved. This phase makes two reproducible code fixes; it does not certify 95% answer accuracy.

## Before and after

| Evidence | Before | After |
|---|---|---|
| Existing working-tree offline suite | 1,146 PASS, 19.23 seconds | 1,156 PASS, 17.24 seconds |
| Focused regressions | Cross-PDF order/score mismatch; oversized full pages reached raster allocation | 11 PASS, including an additional fractional-region rounding test |
| E2E answer accuracy | Saved v98: 49/83, 59.04% | Not measured on this change |
| Strict retrieval Recall@5 | Saved v98: 64/77, 83.12% | Not measured on this change |
| Emitted semantic citation precision | Saved v98: 63/66, 95.45% | Not measured on this change |
| Required-answer citation coverage | Saved v98: 43/77, 55.84% | Not measured on this change |

The baseline contains existing uncommitted work. Existing work and historical evidence were preserved. The first test invocation had 163 fixture setup errors under the sandbox; the completed baseline used a dedicated temporary directory. Elapsed-time differences above are single runs, not a performance claim. During test development, one fixture initially requested an unsupported `page` filter; it was corrected to the supported `program` filter. The comparison oracle uses the same normalized query as the real retriever.

## Changes and their evidence

`src/campusai/retrieval/bm25_index.py` adds shared document-count, token-length and document-frequency statistics without changing persisted index format. `src/campusai/retrieval/hybrid.py` scores metadata-enriched and body-only channels on separate shared scales over exactly the unique selected documents. Previously identical relevant passages received different scores merely because their PDF indexes contained different numbers of unrelated chunks. Another fixture lost the strongest match from its leading rank. The regressions compare real retrieval with BM25 over one logical selected corpus, with filters, document permutations and an unselected private index. They do not supply any answer to inference.

`src/campusai/ingestion/ocr.py` checks rounded pixel bounds before full-page or region raster allocation. Oversized pages raise the existing limit exception and retain completed pages for checkpointing. Small selected regions of a large page remain usable. Four rotations and a fractional clip whose continuous area fits but raster area exceeds the limit are covered. Tests use actual generated PDFs and a controlled recognizer; this establishes resource behavior, not OCR text accuracy. RapidOCR execution remains cooperatively timed, not forcibly terminated mid-inference.

`tests/test_multidocument_bm25.py` and `tests/test_rapidocr_raster_limits.py` contain the new regressions. Existing model, validators, thresholds, user PDFs, gold data and indexes were not changed. The existing source-policy cache fingerprint changes on process restart, so previously cached answers cannot qualify this candidate. The changed multi-document ranking still requires quality/calibration requalification; retaining existing thresholds is not evidence that calibration metrics remain valid.

The staged commit was also exported into an isolated source tree and tested independently of pre-existing uncommitted code: **840 PASS, 6 SKIP, 14.81 seconds**. The six skipped tests require local OCR model/font assets absent from that export; they ran in the complete working-tree suite. This separate result prevents attributing uncommitted fixes to the new commit.

## Remaining work

The saved v98 diagnosis reports routing, omitted conditions, retrieval, context packing, grounding/citation rejection and OCR symbol errors. A/B/C medium experiments additionally show incomplete JSON at the output budget and provider failures; those results are separate cohorts and are not combined with v98. No production model was changed.

No live provider request was made in this phase. The locked-question registry exists; retained journals include SQLite and JSONL attempts. Any future collector must check all relevant attempt stores and use genuinely unasked questions. No Golden100 repetition is authorized by the general goal.

New-source answer accuracy, all required 95% metrics, independent blind holdout, critical hallucination = 0 and cross-user leakage = 0 are not established. Source selection tests do not prove multi-user isolation. A full repository audit and live product qualification remain in progress.

Local phase evidence: `evaluation/results/goal95-20261114/baseline.json` records the initial commit and changed-source hashes. Existing v98 measurements remain in `evaluation/campusai-eval75-v98-20261113/metrics.json` and its retained report; no historical result was overwritten.


## Phase B: model-revision scope and source identity

The dense query-vector cache used `(model_name, device)` whereas indexes bind their vectors to `(model_name, device, model_revision)`. Two controlled-vector fixtures reproduced a wrong cosine score (0 instead of 1) and a dimension mismatch. `hybrid.py` now includes revision in the cache key; the third fixture verifies one encoding remains sufficient for two indexes with the same revision. No model weights or production model selection changed.

`identity_nouns.py` and the corresponding call sites in `institution_scope.py` distinguish generic foreign/domestic school descriptions and degree/discipline phrases from proper source names. They operate on an identity-only view, normalize NFC, retain actual literal source names, preserve separately named unknown schools, and leave substantive query text intact. Comparison aliases following student roles now require verification; comparison wording such as "co giong ... khong" retains both verified sources. Negative tests cover ordinary academic attributes, unknown schools, declined alias verification and a known-source name that resembles degree prose. The service tests use controlled alias outputs, never live providers.

Working-tree verification: **1,195 PASS in 18.87 seconds**, including 35 new grammar/service cases and 3 dense-revision cases. This count includes earlier uncommitted work and must not be attributed solely to the new commit. An independent export of the staged commit passes **878 tests, 6 skipped, 14.83 seconds**; the same six optional local OCR asset tests are absent in the export as in Phase A.

The offline identity audit replays all 83 saved v98 requests and, when present, their saved effective questions before generation. The baseline source snapshot was verified against the complete native runtime manifest. Both sides bind the same request/trace/index hashes; imports are confined to the selected runtime root and index hashes are rechecked. Of these requests, only three component records change: V2-FACT03 and V2-FACT07 no longer report an invented unknown school from generic prose, but still require real alias verification; V2-CROSS01's saved effective question now requests verification of the second institution instead of selecting only the first. This is a component diagnostic with **zero live provider calls**, not three corrected native answers or a new Recall@5/accuracy score. The baseline and saved answers remain unchanged.

Reproduce with `scripts/release/audit_saved_identity_scope.py --source-root <candidate-root> --trace <saved-trace> --index <saved-index> --output <new-receipt>`. Use `--expected-runtime-manifest` to bind a baseline snapshot. Evidence is retained locally in `evaluation/results/goal95-20261114/identity-{before,after}-v3.json` and `identity-diff-v3.json`. Earlier intermediate receipts remain explicitly intermediate.

Remaining limitation: fresh multi-alias comparisons can still need more than one identity clarification; this phase prevents silently answering one side and does not claim complete cross-school accuracy. New-source live evaluation, independent review, OCR character fidelity, multi-user isolation and all required release metrics remain open. The roadmap's accuracy gates for pushing a measured candidate have not been met.


## Phase C: postgraduate scope

The saved NAT02 effective question had lost the word "hoc" in "cao hoc" during fuzzy institution-name replacement. Reproduced with a fictional school, this changes the requested degree before retrieval. `preserve_degree_prefix` now retains that word. Separately, the deterministic undergraduate registration shortcut excluded "thac si" but accepted "cao hoc", "ThS", "postgraduate", "PhD" and similar explicit advanced-degree markers. Those requests now follow the general evidence/generation path. This prevents an unsupported undergraduate answer; it does not fabricate a postgraduate answer.

`degree_scope.py` filters only explicit mismatching registration-chapter headings in the printed source body. General provisions, entry-qualification mentions and comparison/multi-degree requests remain eligible. `tokenizer_vi.py` expands the common "cao hoc" alias; `source_scope.py` recognizes literal TC in an otherwise explicit semester-bound passage. `source_windows.py` admits numeric colloquial credit requests and uses the printed heading when legacy section_path metadata is absent. Numbers, university identities and benchmark-specific expected answers are never inserted into runtime logic.

Validation: 25 new scope/regression cases. Final working-tree suite: **1,220 PASS, 18.03 seconds**. Independent staged source export: **903 PASS, 6 SKIP, 14.84 seconds**; the same six optional OCR asset tests require local assets absent from the export. Earlier pre-extraction full suite: 1,220 PASS, 19.20 seconds. The source-schema mismatch was found using a saved real PDF index, not by rewriting it.

Read-only diagnostic on the saved NAT02 input and identical original indexes: before, the deterministic component emits the undergraduate rule; after, it emits no unsupported deterministic answer and source-field recall selects the actual master's registration clause on physical page23. BM25-only candidate pages change from [18,12,7,12,7] to [18,7,23,6,6]; this is not production hybrid Recall@5 and no native prediction is replaced. There were zero live model calls. Evidence: `postgraduate-before.json` and `postgraduate-final.json` under `evaluation/results/goal95-20261114`; reproducible harness: `scripts/release/audit_saved_registration_scope.py`.

Generation still must select the appropriate full-time/part-time branch and preserve annual/final-term conditions. Fresh production E2E validation remains open; do not count this repaired component as a new PASS in a historical benchmark.
