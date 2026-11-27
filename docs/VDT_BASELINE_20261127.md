# VDT baseline and source-owned page routing

The first development baseline is **22 PASS /78 FAIL =22% across100 turns** on
production ab199ca3, before the repair below. The real Edge web app used the
same original UEL/NTU PDFs and existing Free Tier router. Gold stayed offline.
The60-turn source-disjoint holdout has no opened outcomes.95% acceptance is not
achieved, and this bank cannot be compared directly with earlier banks.

| Metric | Frozen baseline |
|---|---:|
| Answer Accuracy |22/100=22%|
| False rejection or unusable answer, answerable turns |71/95=74.74%|
| Whole multi-turn scenarios |0/5|
| HTTP latency p50 / nearest-rank p95 |7.290s /26.429s|
| Recall@1/@3/@5, conditional generation |NOT VERIFIED; source relevance review pending|
| Citation Accuracy, hallucination |NOT VERIFIED; independent source audit pending|
| MRR, nDCG and ablations |PENDING|

FACT8/20, OCR2/15, NAT8/15, REA1/10, CROSS1/10, CTX0/20, ABS2/5, ROB0/5.
Latency includes failed HTTP attempts but excludes between-turn provider
cooldowns; browser visible-answer p95 was not separately measured.

Source review has now covered47 of the50 answerable ranked requests, in
addition to45 verified early returns without content retrieval.32 turns have
complete source witnesses in actual top5. Three continuation/plan-scope cases
remain unresolved: D039, D043 and D077. The strict Recall@5 count is therefore
bounded by32..35 out of95 answerable turns, **not a finalized score**. Among
the32 currently established eligible turns,18 finals pass; that56.25% is only
a known subset and is not the complete conditional generation metric. The
[partial relevance judgments](../benchmarks/vdt/results/baseline-answer-review/source-relevance-partial.json)
bind actual ordered chunk IDs and content hashes. Per-source/fact metrics,
citation judgments and ablations remain incomplete.

Source review has now covered47 of the50 answerable ranked requests, in
addition to45 verified early returns without content retrieval.32 turns have
complete source witnesses in actual top5. Three continuation/plan-scope cases
remain unresolved: D039, D043 and D077. The strict Recall@5 count is therefore
bounded by32..35 out of95 answerable turns, **not a finalized score**. Among
the32 currently established eligible turns,18 finals pass; that56.25% is only
a known subset and is not the complete conditional generation metric. The
[partial relevance judgments](../benchmarks/vdt/results/baseline-answer-review/source-relevance-partial.json)
bind actual ordered chunk IDs and content hashes. Per-source/fact metrics,
citation judgments and ablations remain incomplete.

All100 turns remain counted, including12 provider abstentions. D047 is flagged
GOLD_REVIEW and stays FAIL: the PDF has a three-working-day faculty procedure
and a separate one-week illness provision. The latter was cited, while the
frozen required procedure was omitted. Gold and source PDFs were not changed.

The first D001 request was blocked by the harness before app/model inference
because DOM replacement left only one selected source. The owner explicitly
authorized exactly one recovery, collected after the other99 turns on the same
production/index candidate. Its original failed journal is retained. No other
old question was resent and no repeat authorization remains.

## Verified repair

The page parser treated `trang/page` inside a source name followed by its year
as a physical-page request.22 answers reported an unavailable page and another
asked which PDF page was intended. The completed fix masks only source-name
spans for locator parsing, using private registry metadata restricted to the
already selected PDFs. It preserves real page requests, bounds, original
questions, sources, index, prompts and models.

| Evidence | Result |
|---|---|
| Initial general source-name regressions |5FAIL/3PASS before|
| Realistic private-metadata regressions |4FAIL/9PASS before ->13PASS after|
| Focused existing/new controls |56PASS|
| Current CI test scope |3305PASS/0FAIL,44.29s; local pytest cache warning|
| Wheel and source/UI content verification |PASS|
| Exact saved-question locator replay |25 decisions change;0 model calls;0 new answers|
| First component web probe |FAIL retained; public metadata lacked the needed field|
| Different new web probe after completed fix |PASS, complete rank1 source,8.120s|

Changed production files: `src/campusai/rag/page_queries.py`,
`src/campusai/web_documents.py`, `src/campusai/retrieval/source_scope.py`.
Regression: `tests/test_source_owned_page_words.py`. A replayed locator decision
is not a recovered answer or a post-fix benchmark PASS. The new web probe is a
one-turn development diagnostic, not independent acceptance.

![Actual new answer on the NTU PDF](media/vdt-source-page-routing.png)

## Reproduction and limitations

The [bank](../benchmarks/vdt/README.md), [source pins](../benchmarks/vdt/source_manifest.json),
[hash commitment](../benchmarks/vdt/bank_manifest.json),
[100-row outputs](../benchmarks/vdt/results/baseline-answer-review/results.csv)
and [raw trace archive](../benchmarks/vdt/results/baseline-answer-review/trace.jsonl.gz)
are separate from inference. The trace preserves actual ranked pre-generation
events, prompts, contexts, drafts, validation, finals and timing. Publication
conservatively redacts identity-document tables and long numeric identifiers;
the receipt hashes the unchanged local originals. Relevance cannot be assumed
from a page match or final citation. Do not use the public outputs as app cache.

Local audit/report: `evaluation/results/vdt-20261127/report.md` and its raw
journals, screenshots, traces, test XML and video metadata. Some baseline video
segments captured Edge's sync dialog, so complete video coverage is NOT VERIFIED.
The final component video records the explicit app tab,45/45 decodable frames,
but ends before the final answer; the actual final screenshot is shown above.
Future collection now holds the final screen before closing video. Old footage
was not reconstructed. Videos stay local, ignored by Git, until owner review.

Next: finish source-relevance/citation review and ablations; repair verified
grounding/alias/packing/completeness causes; then freeze and independently test
the final candidate. No post-fix100-turn score or95% claim is made here.

Follow-up: [source-proved issue-month repair](VDT_ISSUE_MONTH_SCOPE_20261127.md)
retains the frozen correct D001 draft offline. Two separate new web failures
expose context-reference and retrieval problems before that predicate; both
remain counted in their diagnostic report. Routing commit `aadf51ac` passed
all six [CI jobs](https://github.com/trbk07/campusai-university-rag/actions/runs/45979285677).
