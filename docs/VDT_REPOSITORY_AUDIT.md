# VDT repository audit: initial evidence

Status: **in progress**. The initial static inventory and retained native traces
do not constitute completion of an audit of every module or the VDT baseline.
Inventory: local `evaluation/results/vdt-20261127/repository-inventory.json`.
The maintained/historical suite passed3303 tests; this is not answer accuracy.

| Area | Source files | Lines | Main review points |
|---|---:|---:|---|
| Ingestion |33|6838|`pipeline.py`, chunking, OCR recovery, table extraction and source hashes|
| Retrieval |37|6254|`hybrid.py`, institution/source scope, candidate budgets, ranking and reranker activation|
| RAG |90|18631|`service.py`, `grounding.py`, presentation, context packing and source-owned proof|
| Provider clients |15|2762|Router, shared-project quota, cooldowns, bounded retry and request accounting|
| UI assets |11|1347|Actual upload/select/session scope, source display and error handling|
| Scripts |56|5844|Historical collection/scoring, question locks and reproducible runner boundaries|
| Tests |129|18105|Source proof, failure controls, offline assets and CI portability|

Counts were taken before adding the new VDT preparation helpers. Existing
specialized proof modules and large orchestration files increase maintenance
cost. Their size alone does not prove a particular failure or justify a rewrite.

## Verified bottlenecks

| Layer | Direct evidence | Current state / next measurement |
|---|---|---|
| Citation selection / false rejection |Saved P05 has correct ranked source row and draft, but quote selection returnsNone|General code/name/group projection repaired;20 saved first drafts replayed, only P05 changes; native generalization still unproven|
| Context packing |New actual QBU web probe has complete row in raw rank4; packed ev4 ends before all requested numbers|Open; preserve full witness and measure baseline before next edit|
| Source boundary detection |Original QNU OCR text isolated form identifiers and treated retention values as headings|v16 fixed with regression and a separate actual web PASS; existing user indexes not silently migrated|
| Request planning |Saved P06/P19.3 stop before retrieval with prerequisite_subject_ambiguous for a named subject without a code|Open; planner has no evidence that the source lacks the row|
| Numeric application |Saved P11 correct ratio draft loses hypothetical operands; P12 repair drops requested equality application|Open; avoid relaxing numeric verification or calling the model the cause without source proof|
| Cross-source coverage |Saved P13 definition is cut during packing; P14 lacks one required institution's definition in actual top5|Open; retrieval and packing must be separated in ablations|
| Identifier hallucination |Historical P07 accepted a process header as a form identifier|Owner-binding guard plus source chunking repaired; historical FAIL remains in its original score|
| Measurement |Historical banks mix different questions/candidates if naively compared; latest complete old cohort15/24=62.5% predates current candidate|No current VDT baseline, MRR, nDCG or independent acceptance result|
| Web evidence transport |One new harness control connection expired during long ingestion; journal proves no question sent|Periodic browser activity keeps control connection alive; corrected run completed, both videos retained|

## Current measured status

The100-turn frozen development baseline is now complete:22PASS/78FAIL, before
production repairs. Source-relevance/citation review and ablations remain
incomplete.45 answerable requests returned before content retrieval; no final
citation is being used as evidence of pre-generation rank. See the
[baseline report](VDT_BASELINE_20261127.md).

Source-name page parsing was repaired with regressions and a different new web
PASS. Routing commit `aadf51ac` passed all6CI jobs. A subsequent issue-month
presentation guard repair retains D001's saved correct draft offline;38 saved
first drafts were replayed,37 unchanged. Two fresh web probes still FAIL,
one in local-reference resolution and one with missing source evidence across
all8 pre-generation results. Full post-fix accuracy remains unmeasured. See the
[follow-up report](VDT_ISSUE_MONTH_SCOPE_20261127.md). The earlier observations
above are historical findings, not current acceptance claims.

## Baseline boundary

Finish the already-started citation phase, record its source candidate and CI,
then freeze production while building/reviewing the new bank and collecting the
development baseline. Benchmark authoring, source verification and evaluation
instrumentation may continue. They must not use gold as retrieval or generation
input. Retained questions remain locked unless the owner explicitly authorizes
a specific repeat. See the [protocol](VDT_EVALUATION_PLAN.md).

Four proposed-source PDFs have verified byte hashes: UEL109pages, NTU30pages,
TLU24pages and UEB37pages. NTU/TLU have no native text layer. DLU was unavailable
and was replaced before any benchmark questions or predictions, not after a
score. The bank now contains100 development turns and60 holdout turns, committed
by separate question/gold hashes before prediction. Original pages supporting
the current facts were visually reviewed; three authoring drafts remain
quarantined outside the frozen bank. No holdout outcome has been accessed.

Offline OCR of all54 scanned NTU/TLU pages is available solely as an authoring
aid. It has not been approved as ground truth or used to score extraction.
NTU pages26/28 emitted Tesseract region warnings and need image verification.
The original PDF byte hashes remain unchanged. No user index was written.

Retained-history audit checked85 journals and1749 requests: none selects one of
the four new source hashes. Exact question-lock checks passed for160 turns.
This does not establish independence from provider pretraining or constitute an
external human review. The evaluation helpers have32 passing controls covering
source pins, inference-field separation, session order and authoring integrity.

Not yet verified: stable complete-session collection at cohort scale, relevance judgments
for ablations, latency under sustained load, independent holdout reproducibility,
and every acceptance threshold. No item is marked complete from this document.
