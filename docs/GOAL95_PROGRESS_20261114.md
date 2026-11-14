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
