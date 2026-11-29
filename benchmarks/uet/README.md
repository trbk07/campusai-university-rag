# UET evaluation bank and development evidence

The [frozen bank commitment](bank_commitment.json) binds **80 development / 40 held-out turns** to the reviewed 242-record source candidate. It was created before bank predictions. Questions and gold are separate JSONL files; only question rows may enter a collector. `bank_seed.json` retains authoring facts, exact physical-page/HTML-row spans, source hashes, fact families and corpus-absence rationale. The implementing agent authored/reviewed the source and will score the answers; this is a held-out question set, **not blind or independent human qualification**. Owner spot-check of held-out gold has not occurred.

| Group | Development | Held-out |
| --- | ---: | ---: |
| Programmes, codes and quotas | 13 | 7 |
| Methods and conditions | 17 | 8 |
| Cutoffs and entry thresholds | 13 | 7 |
| Tuition and scholarships | 10 | 5 |
| Procedures and contact | 10 | 5 |
| Follow-up turns | 7 | 3 |
| Corpus absence, scope and false premises | 10 | 5 |

Fact families and complete conversations stay within one split. The held-out set has 35 critical turns and 21 version/year-sensitive turns, exceeding the roadmap minima of ten and five. These are authoring flags, not passed tests. Both sets share the authorized corpus, including the same tables; separating programme/year facts reduces direct reuse but does not establish statistical independence. Historical diagnostics and the native pilot remain development exposure. Absence claims concern the locked corpus and product scope, not the entire Internet. Application-date conflicts remain unresolved.

`native_cohorts.json` preselects the 20-turn baseline, a different 40-turn development check and eight eligible buffer turns before rankings or generation. Twelve development turns are offline-only because their facts/intents were previously attempted natively or because a complete follow-up conversation is selected in place of a standalone paraphrase. The unused buffer capacity is not filled with repeats. Cohort predictions from different candidates must never be pooled into accuracy.

The [initial lock preflight](bank_lock_preflight.json) checked all 120 normalized question hashes against the canonical registry and 112 retained journals. That check detects exact normalized questions; it does not prove semantic novelty. The native exclusions add a conservative fact/intent check. Recheck the registry and every retained journal immediately before live collection; this receipt does not unlock or authorize repeats.

```powershell
$env:PYTHONIOENCODING = 'utf-8'
.venv/Scripts/python.exe -m scripts.evaluation.freeze_uet_bank --index data/uet/index-release-reviewed-final-20261129
```

The verification rebuilds source bindings from the seed, checks exact generated files, group counts, conversations and critical/version minima, then verifies the immutable commitment. Gold or source corrections must retain the original commitment and results with an explicit correction record. The bank freeze is separate from the later final candidate freeze. No final accuracy score exists yet.

## Frozen-bank retrieval ablation — 29 November 2026

All 80 development questions ran offline against the same 242-record index, real pinned BGE-M3 and serving scope/year/code filters. The common pool is ten results per retriever, with RRF k=60 and equal weights. A separate run uses the actual serving pool of eight and its whole-record 8,000-character packer. No held-out query or provider request was executed. The implementing agent reviewed 688 query/chunk judgments from the union and required source witnesses, including explicit alternatives for copied certificate conditions and conditional scholarship paragraphs. Grade 2 supplies a required witness, grade 1 is partial context, and grade 0 does not support the requested facts. Strict recall requires every witness unit; MRR/nDCG use the reviewed graded relevance. [Raw ranks](results/ablation/raw-rankings.json) · [Judgments](results/ablation/qrels.json) · [Scores](results/ablation/scores.json)

| Configuration | Strict R@1 | Strict R@5 | Strict R@10 | MRR@10 | nDCG@5 | p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A: BM25 | 55/70 | 62/70 | 64/70 | 0.8934 | 0.8716 | 1.72 / 2.77 ms |
| B: Dense | 55/70 | 61/70 | 63/70 | 0.9217 | 0.8843 | 370.75 / 500.85 ms |
| C: Hybrid | 59/70 | 63/70 | 64/70 | 0.9500 | 0.9226 | 366.57 / 453.80 ms |
| Serving hybrid (pool eight) | 59/70 | 63/70 | 64/70* | 0.9500 | 0.9229 | 362.04 / 450.46 ms |

*Serving returns at most eight records. Ten absence/scope turns are excluded from the evidence denominator, not counted as correct answers. Timings cover all 80 observations in fixed A/B/C/serving order, with no concurrent test suite; the first dense observation includes a 24.33-second cold model load. These local measurements do not include generation and establish no public latency SLA. Total raw collection took 109.68 seconds. D (existing reranker) was not run: no reviewed/pinned local assets were available in the model/config inventory. No model was downloaded or substituted.

Serving packing retained complete evidence for **64/70** answerable turns. The seven Recall@5 misses are: SAT validity and X06 questions filtered to programmes; two explicit-code entry thresholds losing the shared scale/priority paragraph; a combined threshold/conversion query; general eligibility filtered to threshold rows; and scholarship membership/conditions ranked below five (both reach the serving pack). Hybrid has the strongest measured strict Recall@5 and remains the baseline. No runtime change was made after this measurement. Preserve this baseline before the planned native cohort and any generic remediation; do not optimize on the held-out set.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.venv/Scripts/python.exe -m scripts.evaluation.ablate_uet_retrieval --index data/uet/index-release-reviewed-final-20261129 --output <new-raw-rankings.json>
.venv/Scripts/python.exe -m scripts.evaluation.score_uet_ablation --index data/uet/index-release-reviewed-final-20261129
```

The collector accepts development questions only. The scorer reads retained ranks and judgments and refuses unjudged candidates or changed source content. Existing evidence files are not overwritten; use a separate directory for a justified new candidate, retain its raw ranks and review its union before scoring. No answer-accuracy or final quality gate follows from these development retrieval scores.

## Existing-variant common-qrels follow-up - 29 November 2026

All four already-collected variants now share 1,390 explicit judgments:688 original unchanged and702 supplemental (665 irrelevant,37 partial,0 new complete witnesses). All modes/ranked/packed candidates are covered; no new retrieval/provider/held-out request. Selected serving strict R@5 remains66/70 and packing68/70; common-pool MRR@10 is0.9548 and nDCG@5 is0.8898, compared with baseline0.9500/0.8744. Four programme top-five regressions remain. Expanded ideal relevance changes nDCG from the historical table above; compare only scores using identical qrels. Same-agent whole source-witness review is not atomic fact recall, answer accuracy or a final gate. [Explicit decisions, protocol, all modes and reproduction](results/union-adjudication-20261129/README.md).

## Historical retrieval diagnostics

This historical 12-turn diagnostic exercises the serving retrieval path against the 170-record UET pilot. Eleven turns expect a specific reviewed passage or row and one checks abstention when the snapshot lacks 2027 tuition. The cases were authored and checked against the same pilot sources. Use them for development regression checks; they are separate from the frozen 80/40 bank.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
uv run --no-sync python -m scripts.evaluation.check_uet_retrieval data/uet/index-pilot-tuition benchmarks/uet/retrieval_diagnostic.json evaluation/results/uet-pilot/retrieval-diagnostic.json
```

The runner verifies each required span and its year and topic, then checks that all required rows appear in the top five. The receipt records the bank digest, index fingerprint, encoder revision and retrieved IDs. The pilot retrieved all required evidence for 11 of 11 answerable turns and returned insufficient evidence on the remaining turn. The run made zero provider calls and measured retrieval only.

Before any browser or provider evaluation, check the retained lock registry and journals under the protocol in the roadmap. [Evaluation roadmap](../../plan.md) · [Offline receipt](../../evaluation/results/uet-pilot/retrieval-diagnostic.json)

## Certificate and subject-combination diagnostic

`methods_diagnostic.json` contains eight additional development questions reviewed against physical pages 2-3 of Decision 659/QD-DHCN. Certificate gold includes the applicable row and its four-skill, validity and online-exam conditions. On the 205-record snapshot, strict evidence Recall@5 was 8/8. The original diagnostic on that same snapshot remained 11/11 answerable turns and 1/1 insufficient-evidence turn. Neither run called a provider. They are separate development diagnostics, not final evaluation or an aggregate accuracy score.

```powershell
uv run --no-sync python -m scripts.evaluation.check_uet_retrieval data/uet/index-pilot-methods benchmarks/uet/methods_diagnostic.json benchmarks/uet/results/methods-diagnostic.json
```

The 29 November reproduction used the rebuilt directory `data/uet/index-pilot-certificates`; its corpus fingerprint equals the existing `index-pilot-methods` snapshot. Compact receipts retain the corpus and bank digests and retrieved IDs. [Methods receipt](results/methods-diagnostic.json) · [Regression receipt](results/retrieval-certificates-diagnostic.json)

## Amended-source regression

`release_source_diagnostic.json` adapts these 20 existing development turns to the amended PDF identities. It does not add held-out questions or resend any question to a provider. The 237-record source candidate retrieved every required span for 19/19 answerable turns and the expected absence for 1/1. All predictions in this receipt use the same candidate. No score is combined with historical candidates. This diagnostic does not measure answer accuracy or complete the 80-turn ablation. [Receipt](results/release-source-diagnostic.json) · [Source review and reproduction](../../docs/UET_DATA.md#amended-source-candidate--29-november)

The later 239-record conditions candidate and 242-record reviewed-source candidate each independently retained 19/19 answerable evidence hits and 1/1 absence on the same offline development cases. Their separate receipts bind their corpus fingerprints; no predictions are pooled. [239-record receipt](results/conditions-source-diagnostic.json) · [242-record receipt](results/reviewed-source-diagnostic.json). The questions do not cover all newly added award/eligibility facts and do not replace the planned bank or native evaluation.
