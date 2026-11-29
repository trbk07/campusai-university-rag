# Common-pool development retrieval adjudication - 29 November 2026

Status: **COMPLETE for the retained source-witness review; no final acceptance claim.** This supplements four existing frozen development rank artifacts. No retrieval, encoder, generation, provider or held-out request was made. The selected eligibility-explicit runtime remains unchanged; there is no fifth variant or new candidate selection.

## Review scope and limitations

The original 688 query/record judgments remain byte-for-byte preserved in their source file and unchanged within the merged qrels. A fixed packet exposed 702 previously unjudged pairs across 58 of the 80 development turns and 125 source records. Every pair now has an explicit same-agent decision: 665 irrelevant, 37 partially relevant and zero new complete source-witness units. The common qrels contain 1,390 judgments. All ranked and packed records from all modes of every retained variant are judged.

Grade 2 establishes a complete original required source-witness unit; grade 1 supplies reviewed requested evidence but no complete unit; grade 0 supplies none. Required units are whole source witnesses, not atomic fact fragments. This closes missing judgments in the saved union, not the broader fact-level or final answer-accuracy gate. The implementing agent authored and reviewed the bank. Rank/variant labels were omitted from the packet, but prior outcomes were known: the review is neither blind nor independent. Original judgments were not revised; this is not an independent re-audit of those 688 labels.

Programme identity counts as partial only when the question requests it. Repeating a programme name already supplied by the user, a different amount or a different administrative stage does not suffice. A capacity-only follow-up needs capacity evidence. Missing manual decisions fail scoring; unknown is never assigned grade 0 automatically.

## Serving comparison on identical common qrels

| Existing variant | Strict R@1 | Strict R@5 | Strict R@10* | Packed complete | MRR@10 | nDCG@5 | Original p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ablation | 59/70 | 63/70 | 64/70 | 64/70 | 0.9500 | 0.8744 | 362.04 / 450.46 ms |
| eligibility-20261129 | 50/70 | 61/70 | 64/70 | 64/70 | 0.9333 | 0.8561 | 381.35 / 446.09 ms |
| eligibility-scoped-20261129 | 50/70 | 63/70 | 65/70 | 65/70 | 0.9405 | 0.8687 | 112.76 / 132.33 ms |
| eligibility-explicit-20261129 | 54/70 | 66/70 | 68/70 | 68/70 | 0.9548 | 0.8898 | 114.61 / 141.37 ms |

*Serving returns at most eight records. Recall/ranking denominators contain 70 answerable turns; ten absence/scope turns are excluded rather than counted as correct. Original timings cover all 80 observations, differ in warm-cache/runtime order and are not a new controlled performance experiment, causal speedup claim or public SLA. Reranker remains NOT RUN because no pinned local assets were available.

Strict witness recall is unchanged because no new complete unit was established. Compared with baseline, the selected variant gains seven top-five hits and loses four: `uet-p-cn1`, `uet-p-cn4`, `uet-p-cn10`, `uet-p-cn11`. The remaining packing misses are `uet-p-cn1` and `uet-p-cn10`; six packing gains and two losses give 68/70 versus 64/70. Stronger aggregate recall does not erase these regressions.

Expanded graded qrels change the ideal nDCG denominator. Baseline serving nDCG@5 is now 0.8744 on this common pool; its historical 0.9229 used a smaller pool and remains untouched. That difference is not a runtime regression. Compare variants only within the new common-pool scores. MRR counts partial/full relevance; a high MRR does not establish a complete answer. Native baseline20 and stopped dev40 results remain separate and are not pooled here.

## All retained modes

| Variant / mode | Strict R@1 | Strict R@5 | Strict R@10 | MRR@10 | nDCG@5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ablation / bm25 | 55/70 | 62/70 | 64/70 | 0.8934 | 0.8314 |
| ablation / dense | 55/70 | 61/70 | 63/70 | 0.9217 | 0.8383 |
| ablation / hybrid | 59/70 | 63/70 | 64/70 | 0.9500 | 0.8741 |
| ablation / serving_hybrid8 | 59/70 | 63/70 | 64/70 | 0.9500 | 0.8744 |
| eligibility-20261129 / bm25 | 49/70 | 60/70 | 62/70 | 0.8510 | 0.8118 |
| eligibility-20261129 / dense | 47/70 | 56/70 | 59/70 | 0.9205 | 0.8110 |
| eligibility-20261129 / hybrid | 49/70 | 61/70 | 65/70 | 0.9262 | 0.8497 |
| eligibility-20261129 / serving_hybrid8 | 50/70 | 61/70 | 64/70 | 0.9333 | 0.8561 |
| eligibility-scoped-20261129 / bm25 | 50/70 | 60/70 | 63/70 | 0.8601 | 0.8190 |
| eligibility-scoped-20261129 / dense | 47/70 | 58/70 | 64/70 | 0.9225 | 0.8221 |
| eligibility-scoped-20261129 / hybrid | 49/70 | 63/70 | 68/70 | 0.9310 | 0.8590 |
| eligibility-scoped-20261129 / serving_hybrid8 | 50/70 | 63/70 | 65/70 | 0.9405 | 0.8687 |
| eligibility-explicit-20261129 / bm25 | 50/70 | 66/70 | 68/70 | 0.8882 | 0.8553 |
| eligibility-explicit-20261129 / dense | 51/70 | 59/70 | 64/70 | 0.9348 | 0.8306 |
| eligibility-explicit-20261129 / hybrid | 53/70 | 65/70 | 69/70 | 0.9476 | 0.8807 |
| eligibility-explicit-20261129 / serving_hybrid8 | 54/70 | 66/70 | 68/70 | 0.9548 | 0.8898 |

## Evidence and reproduction

- [Pre-scoring protocol and bound input hashes](protocol.json).
- [Source catalog with exact contents](source-catalog.json), [question/required-fact packet](review-packet.json) and [explicit manual decisions](manual-decisions.json).
- [Supplemental judgments](supplemental-qrels.json), [merged common qrels](merged-qrels.json) and [per-query/per-group scores for every variant](scores.json).
- [Original immutable judgments](../ablation/qrels.json) and [historical scores](../ablation/scores.json).

The scorer checks input hashes, original/dev/index/variant bindings, unchanged query contexts, exact source content, complete union coverage, duplicate/overlapping decisions, unit assignments and packed-record membership. It reuses the existing ranking metric implementation. It cannot independently prove the semantics of an agent-authored label; exact-quote checks are structural checks, not a semantic judge. Existing outputs are never overwritten.

```powershell
.venv/Scripts/python.exe -m scripts.evaluation.score_uet_union `
  --root benchmarks/uet/results/union-adjudication-20261129 `
  --index data/uet/index-release-reviewed-final-20261129 `
  --output .local_artifacts/union-review-reproduction
```

The output path must not already contain the three output JSON files. Compare its parsed JSON with the retained outputs. This reads saved JSON only; no model assets are loaded and no evaluation lock is consumed. Do not rerun retrieval or resend locked questions to reproduce these scores.

Focused validation: 18 tests PASS in 0.11 seconds, including missing/overlapping labels, changed sources, query drift, packed-record drift, held-out rejection, source-unit/quote checks and duplicate JSON keys. The first attempt had 17 passes and one temporary-directory permission setup error; its receipt is preserved separately. [Successful JUnit](../../../../docs/evidence/uet-validation-20261129/union-focused.xml).

Offline QA:18 focused scoring tests PASS; initial full run3531 PASS/1 FAIL/1 skip (Windows socket reset instead of413), isolated public-server9 PASS, then one full unchanged-code rerun3532 PASS/1 Windows symlink skip in80.52s. The intermittent reset has no proven root cause and is not claimed fixed; all receipts retained. Five local tests belong to the untracked owner identity-cache file and are excluded from this commit; canonical CI has a different test count. [Validation receipt](receipt.json).

Source/evidence commit `3110750e` passed all six canonical CI jobs in3m10s (four Linux/Windows matrix jobs plus package/container). [CI receipt](ci.json). Per-case CI artifacts were not downloaded; no new inference or public hosting was verified. A following documentation-only receipt commit has separate automatic CI and does not change this tested source.
