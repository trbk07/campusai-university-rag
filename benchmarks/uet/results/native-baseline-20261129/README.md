# Partial native baseline — 29 November 2026

Status: **INCOMPLETE / service errors**. The preselected baseline still has 20 turns:
four attempted once, 16 unattempted. This is development evidence, not final
accuracy, an independent review or a release acceptance result.

| Turn | Observed outcome | Strict evidence at 5 / packed | Total seconds |
| --- | --- | --- | ---: |
| `uet-p-cn5` | Provider overload; HTTP 503, no draft | Complete / complete | 16.303 |
| `uet-p-cn11` | Answer includes CN11, 7520216 and 140; correct amended-PDF page-5 row citation | Complete / complete | 28.098 |
| `uet-p-cn18` | Provider returned a draft; validator rejected it; HTTP 503 labelled provider unavailable | Complete / complete | 9.611 |
| `uet-m-d-hsa-validity` | Provider overload; HTTP 503, no draft | Complete / complete | 26.312 |
| Remaining 16 | NOT RUN; remain in the planned denominator | Not measured natively | — |

Same-agent source review finds one complete delivered answer, three unusable
responses and 16 uncollected turns. No full-cohort accuracy or final gate is
reported. Citation quality cannot be generalized from one delivered citation.
Four actual provider attempts occurred, two transport failures and two transport
successes. The latter identify the actual model as `gemini-3.5-flash-lite`.
Cold encoder startup is included in each segment's first turn. These four
observations do not establish a warm/public p95 or stability SLA.

The corpus/index, serving source, pinned BGE-M3, provider profile and environment
are identical across the three linked collection segments. The collector gained
an audited continuation option between segments one and two; this changed no
serving function, prompt or validation rule. Continuation checks runtime hashes,
the frozen cohort and durable attempt prefixes, and refuses to restart a partially
attempted conversation. It checks locks for only the unsent suffix. No question
was resent, and failures remain locked. The newest preflight checks 116 retained
journals and finds the remaining 16 question strings unattempted. No held-out
question has run. This is not the final candidate freeze.

The workstation has optional other-provider credentials. Factory inspection
without an explicit override would select `SmartAIRouter`. Before any baseline
request, the collector explicitly set `CAMPUSAI_MULTI_PROVIDER=false`, verified
the concrete Gemini client, and retained that setting. There was no fallback,
credential rotation, quota-path change, retry or paid request. The local quota
snapshot initially recorded three previous daily reservations and zero active
leases/cooldown; its historical provider observations are not a current quota
entitlement check. A later actual overload was retained, and collection stopped
before the next question. A continuation used the next new question after the
existing cooldown, without a provider health probe.

The first elevated setup could not read the newly built index. A sandboxed setup
then failed because Chrome's GPU process could not start. Neither setup reserved
or sent a question. Only the exact index files/directory, empty journal and lock
registry needed by the owner process received read access; no recursive ACL reset
was performed. The actual browser runs then used the owner process and kept
screenshots, HTTP trace, ranks, eligibility sets, exact packed inputs, raw provider
responses, parsed drafts, final responses and validation/timing stages.

## Saved-draft diagnosis

The [offline replay](draft-replay.json) makes no provider request and changes no
answer or production code. It reproduces two independent CN18 claim failures:

1. The claim adds admission year 2026 although its exact support quote has no year.
   The validator therefore rejects an unsupported numeric marker, despite the
   correct year being present in server scope/source metadata.
2. The second quote crosses the combined row/footnote separator. The source
   fragments are individually preserved, so the exact-fragment guard rejects it.

The packed generator input currently exposes combined content but omits those
fragment boundaries. A future generic prompt/input change should expose each
fragment and explain the year/quote contract; the guards should remain enabled.
The HTTP layer also conflates response validation with provider unavailability.
Do not fix or retune from held-out questions. Finish or explicitly close this
partial baseline before measuring a different candidate; do not pool predictions.

## Evidence and reproduction

- [Summary, denominator and runtime hashes](summary.json).
- [Browser receipts, screenshots and compact recording manifests](../../../../docs/evidence/uet-baseline-20261129/).
- Local videos, still retained pending owner review:
  `.local_artifacts/uet-baseline20-20261129-r2/videos/web-session.mp4` (36.97 s),
  `-r3/videos/web-session.mp4` (81.79 s), and `-r4/videos/web-session.mp4` (47.09 s),
  using the same directory-name prefix. MP4s and full frame manifests remain local.

Recompute the summary without inference:

```powershell
.venv/Scripts/python.exe -m scripts.evaluation.summarize_uet_native --leaf .local_artifacts/uet-baseline20-20261129-r4/results.json --output <new-summary.json>
.venv/Scripts/python.exe -m scripts.evaluation.replay_uet_draft --results .local_artifacts/uet-baseline20-20261129-r3/results.json --question-id uet-p-cn18 --output <new-replay.json>
```

The current collector can preflight or continue only unattempted turns with
`--cohort baseline20 --resume-from <r4/results.json> --resume-journal
evaluation/uet-baseline20-20261129-r4/attempts.sqlite3`, plus the unchanged index,
Chrome path and new output/journal directories. Never restart the cohort from
turn one. Retain all historical segments and the 20-turn denominator.
