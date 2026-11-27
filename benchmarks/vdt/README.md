# CampusAI VDT benchmark

**Development baseline:22/100 under the frozen rubric. Acceptance is not met.**

The planned bank contains 160 questions: 100 development and 60 independent
holdout questions, separated by university and original PDF. Questions, gold
answers, source evidence and results will be published after verification.
The authored bank now contains **100 development turns in 85 conversations** and
**60 holdout turns in 52 conversations**. The [bank commitment](bank_manifest.json)
pins questions and gold separately, before the first prediction. The current
development files are [questions](bank/development-v1.questions.jsonl) and
[offline gold](bank/development-v1.gold.jsonl). Holdout content remains local
until the final candidate is collected; its hashes are already committed.
Three pre-inference authoring drafts were quarantined in
[gold review](gold_review.json): ambiguous negation, a wrong table column and
damaged text encoding. No measured failure was removed or relabeled.

[Reviewed baseline outputs](results/baseline-answer-review/results-reviewed.csv) and the
[compressed, identifier-redacted trace](results/baseline-answer-review/trace.jsonl.gz)
contain all100 actual web answers from production ab199ca3. Their
[publication receipt](results/baseline-answer-review/publication.json) binds the
unchanged local originals. Latest [metrics](results/baseline-answer-review/baseline-reviewed-metrics.json)
are source-fact Recall@5=35/95=36.84%, conditional final accuracy=19/35=54.29%,
emitted semantic citation precision=29/29=100%, and complete cited-answer
coverage=20/95=21.05%. Original first-pass CSV and partial review files are
historical. Relevance comes from ordered pre-generation chunks and original
source inspection, never from a final citation's presence.
D047 is a post-collection GOLD_REVIEW and remains FAIL under the frozen rubric.
The [baseline report](../../docs/VDT_BASELINE_20261127.md) explains the one explicitly
authorized pre-inference harness recovery, provider errors and video limitations.

See the [evaluation protocol](../../docs/VDT_EVALUATION_PLAN.md) for the order of
work, acceptance thresholds, fixed denominators, question locks, video retention
and retrieval/grounding ablations. The [source manifest](source_manifest.json)
pins four downloaded original PDFs by SHA-256, from UEL, NTU, TLU and UEB.
The NTU and TLU files are scanned documents with no native text layer. Original
PDFs remain unchanged and local. Gold answers/evidence and group labels must
never be application inference inputs.

Evidence entries bind physical pages, character offsets and extracted-text
hashes. Scan transcriptions are explicitly marked as OCR authoring views, with
render and transcript hashes; relevant original pages were visually inspected.
A page locator is **not** a relevant-chunk judgment. Rank metrics must check
whether actual ordered chunks support the required facts and conditions.
The original [seed](development.seed.json), proposal files and quarantined
drafts are authoring history, never an alternate scoring bank. The collector
reads only the separate questions file for inference. All questions in each
split select both source PDFs, without a gold-source selection oracle.

Preflight checked 85 retained journals containing 1,749 requests: no selected
document hash matches these four PDFs. Exact question-lock checks passed for all
160 turns. This establishes retained-history disjointness, not independence from
model pretraining or an external human review.

Download and verify sources:

```powershell
.venv\Scripts\python.exe -m scripts.evaluation.download_sources --manifest benchmarks/vdt/source_manifest.json --directory .local_artifacts/vdt-20261127/sources --receipt .local_artifacts/vdt-20261127/download-check.json
```

Reproduce the current development bank into a fresh prefix without overwriting:

```powershell
.venv\Scripts\python.exe -m scripts.evaluation.assemble_bank --additional benchmarks/vdt/development.additional.reviewed.json --sources .local_artifacts/vdt-20261127/sources --ocr .local_artifacts/vdt-20261127/ocr-pages --split development --include-prior --output-prefix .tmp/vdt-bank/development
```

Reconstruct scan authoring views with `scripts.evaluation.extract_scan_pages`.
Engine/version and language-model hashes must match the evidence bindings.
`scripts.evaluation.collect_browser_bank` drives actual upload and chat controls,
starts fresh independent conversations, preserves multi-turn sessions, records
ranked pre-generation events, actual prompts, drafts, validation, finals and
stage timings, and saves screenshots plus local video. It has no gold argument,
checks the frozen production files before requests, and never retries a question.
Videos remain ignored by Git until owner review; raw traces are not an accuracy
score until source-based offline grading is complete.

Reproduce reviewed baseline metrics offline into a fresh output directory:

```powershell
.venv\Scripts\python.exe -m scripts.evaluation.score_saved_bank --trace benchmarks/vdt/results/baseline-answer-review/trace.jsonl.gz --questions benchmarks/vdt/bank/development-v1.questions.jsonl --gold benchmarks/vdt/bank/development-v1.gold.jsonl --reviews benchmarks/vdt/results/baseline-answer-review/judgments.json --output .tmp/vdt-offline-score
```

The scorer has no provider or application call path. It applies published manual
judgments to the captured final answers and actual rank order; it does not
perform a new automatic semantic review. The [reproduction receipt](results/baseline-answer-review/reproduction.json)
binds every input and deterministic output. Expected answers stay offline.

The [document-owner identity repair](../../docs/VDT_DOCUMENT_OWNER_IDENTITY_20261127.md)
publishes separate initial/final native diagnostic traces and source-reviewed
results. These narrow probes are not a new full-benchmark accuracy measurement.
