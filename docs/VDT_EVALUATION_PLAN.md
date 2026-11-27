# VDT evaluation protocol

Status:100-turn development baseline collected; frozen-rubric answers22/100.
Retrieval/citation review, ablations and independent acceptance remain pending.
This protocol implements the owner's updated checklist. Historical evaluations
remain separate; successful unit tests are not answer-accuracy measurements.

## Sequence

1. Finish and record the table-citation change that was already in progress when
   the objective changed. Its saved-draft baseline and new web check remain
   component diagnostics, outside the VDT benchmark.
2. Audit the repository and freeze a source commit, dependencies, PDF hashes,
   index settings, model/provider policy, context budget and scoring rules.
   Stop further production changes until the development baseline is collected.
3. Build **160 questions: 100 development and 60 holdout**. Split by university
   and document, rather than randomly splitting neighboring questions from one
   PDF. Verify source spans and physical pages against original PDFs before
   freezing questions and gold. Check retained question locks and semantic
   duplicates. Unavailable or access-restricted sources are replaced before
   the bank is frozen, never after seeing model answers.
4. Collect the 100-question development baseline through the actual local web
   app. Only questions, selected PDFs and genuine conversation history enter
   inference. Keep expected facts, evidence annotations and group labels offline.
   Save actual pre-generation ranked chunks, packed context, drafts, validation,
   final answers, citations, timing, screenshots and local session video.
5. Diagnose failures from that frozen run and make general fixes with regression
   tests and before/after evidence. Any reuse of locked questions requires the
   owner's explicit exception for a specified run; this protocol is not reuse
   authorization. Never replace failed attempts with favorable retries.
6. Freeze the final candidate before accessing holdout outcomes. Run the 60
   holdout questions once, on separate original university PDFs. Do not tune on
   those outcomes and continue calling the same split independent. Additional
   development after opening holdout needs a new independent holdout.
7. Publish the frozen benchmark, source URLs/hashes, gold/evidence, scripts,
   attempt accounting, raw results and limitations. Keep credentials, private
   runtime and local videos out of Git. Update the English README with measured
   results only. The benchmark is public after release and cannot be described
   as permanently blind.

The initial proposed sources are not yet accepted, downloaded or frozen merely
because they appear in the source manifest. Their accessibility, bytes and
previous-use status must be verified first. Independence here requires disjoint
documents/universities and no outcome-based tuning; a separate human review is
not claimed unless it actually happens.

## Bank composition

| Group | Development | Holdout |
|---|---:|---:|
| FACT | 20 | 15 |
| OCR / table extraction | 15 | 5 |
| Natural language | 15 | 5 |
| Reasoning | 10 | 10 |
| Cross-source | 10 | 5 |
| Multi-turn turns | 20 | 10 |
| Answer absent from selected sources | 5 | 5 |
| Robustness / false premises | 5 | 5 |
| Total | **100** | **60** |

Multi-turn scenarios preserve the same session and selected-source history;
independent questions use fresh conversations. Category membership is offline
metadata. Do not pad the bank with superficial paraphrases of attempted items.
Ambiguous gold is flagged for source review and remains in attempt accounting.
All changes to frozen gold require a documented correction and separate score,
never a silent edit to improve acceptance.

## Metrics and ablations

Report development and holdout separately, with fixed denominators and missing,
timeout and provider-error turns included in end-to-end accuracy.

- Answer Accuracy: all required facts, conditions and conclusions must be right.
- Recall@1/@3/@5: required evidence in the actual pre-generation order. Report
  strict complete-question recall and per-source/fact recall separately.
- MRR and nDCG@5: use frozen, source-verified relevance judgments on the union
  of each retrieval variant's candidates; a same-page hit alone is insufficient.
  Report unverified judgments as such, rather than inferring relevance from
  final citations or historic evidence lists.
- Citation Accuracy: semantic support of emitted citations, plus complete
  cited-answer coverage to expose systems that gain precision by abstaining.
- False Rejection Rate: answerable turns with refusal or no usable answer,
  divided by all answerable turns. Separate provider/transport failures from
  grounding rejections without dropping them from the system-level rate.
- Latency: p50 and nearest-rank p95 over all observed end-to-end attempts;
  disclose missing timing, provider retries, warm/cold cache and stage timing.
- Also report conditional generation, group scores, hallucinations, token usage,
  active providers and actual free-tier limitations.

Compare BM25, Dense, Hybrid and Reranking against the same frozen questions,
original PDFs, index snapshot, candidate pool and relevance judgments. Separate
local retrieval-only timing from full web answer latency. A reranking ablation
must actually run its named reranker; a configured-but-unused model is not an
ablation. Grounding ablation compares saved raw drafts with validated final
answers offline, preserving the same inputs. It must never disable production
validation or publish an unchecked draft as a verified app answer.

Acceptance requires **Answer Accuracy >=95%, Recall@5 >=90%, Citation Accuracy
>=95%, False Rejection Rate <=5%**, plus reproducible results on the independent
holdout, passing regressions/CI and actual web evidence. Every unchecked or
unverified requirement remains open. Use only the authorized free providers.
