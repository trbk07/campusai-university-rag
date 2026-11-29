# Completed native development baseline - 29 November 2026

All 20 preselected turns were collected once on the same frozen serving candidate, across four linked segments. Same-agent source review gives **11/20 complete responses (55%)**, including eight complete cited answers and three correct abstentions. This development baseline does not meet release quality and is not the final held-out evaluation. HTTP success alone is not a semantic PASS.

| Observation | Result |
| --- | ---: |
| Complete delivered responses / planned turns | 11/20 |
| Complete cited answers / answerable turns | 8/17 |
| Complete source evidence at five / answerable turns | 17/17 |
| Complete packed evidence / answerable turns | 17/17 |
| Supported, correctly located emitted citation cards | 9/9 |
| Validation failures, with successful provider transport | 6 |
| Provider transport failures | 2/19 attempts |
| Incomplete delivered answers | 1 |

The scholarship answer correctly states that eligibility is conditional but omits the required later school announcement, so it fails completeness despite having a supported citation. The tuition answer explicitly says academic-year 2026-2027 tuition, which conveys an annual amount; a literal slash-year token is not required for semantic equivalence. No unsupported critical number was observed in delivered answers. The small emitted-citation denominator does not establish broad grounding reliability.

The old HTTP handler labelled all eight failures as provider unavailable. Six were actually source-validation failures. They remain baseline failures; no saved draft has been substituted for a delivered response. Nineteen provider attempts occurred; the future-year absence turn made no provider request. Segment cold starts remain included in timing. See the exact p50/p95 and per-turn semantic reasons in the review receipt.

- [Immutable completed summary and raw runtime bindings](completed-summary.json)
- [Per-turn semantic judgments and denominators](semantic-review.json)
- [Historical partial report](partial-README.md) and [partial summary](summary.json)
- [Browser traces, screenshots and compact recording manifests](../../../../docs/evidence/uet-baseline-20261129/)
- [20/20 locks and fresh dev40 preflight across 117 journals](../../../../docs/evidence/uet-baseline-20261129/completed-lock-audit.json)

## Evidence and review feedback

The final segment is `.local_artifacts/uet-baseline20-20261129-r5/results.json`, with journal `evaluation/uet-baseline20-20261129-r5/attempts.sqlite3`. Its actual-browser video is `.local_artifacts/uet-baseline20-20261129-r5/videos/web-session.mp4`, **381.25 seconds (6 minutes 21 seconds)**, SHA-256 `b8b3291b40c67f6e483c981ff0c7b6b8ef0df966aab46131e2c46e449977a074`. Answers hold for 12 seconds and expanded sources for eight seconds. It contains all remaining 16 turns, including errors; it is not a selected-success montage.

The owner has reviewed r2/r3/r4 and reported that they mostly show provider-unavailable errors. This feedback is retained in `owner-review.json`. These three videos remain local because no deletion request for them has been received. The r5 and validation-fixture recordings have not yet been reviewed. MP4s remain excluded from Git; compact manifests, screenshots, traces and source bindings remain auditable. The previously reviewed 114.79-second pilot was already deleted under separate explicit authorization.

## Bounded remediation after baseline collection

Two development-derived groups are being evaluated: source eligibility/shared conditions, and the generation/validation input contract. No held-out query has run, no locked question is resent, and the frozen bank/source snapshots remain unchanged.

The generator now receives reviewed admission-year metadata and exact fragment boundaries. Explicit year phrases can bind only to that cited record; other numeric markers still require literal support. Cross-fragment fabricated quotes and multi-record numeric claims remain rejected. Offline replay of the 17 unchanged saved drafts accepts four previously rejected year-only drafts and still rejects CN18 fragment crossing and the CN8 multi-record numeric claim. This is a validator diagnostic, **not a new native accuracy score**. [Replay receipt](remediation-draft-replay.json)

Validation failures now return HTTP 502 `answer_validation_failed` and a distinct source-check message. Genuine provider failures retain HTTP 503; quota errors retain HTTP 429. A real local Chrome fixture passes **34/34 checks**, including the distinction, with zero provider calls. [Checks and recording metadata](../../../../docs/evidence/uet-validation-20261129/)

Recompute the raw summary without inference using `python -m scripts.evaluation.summarize_uet_native --leaf .local_artifacts/uet-baseline20-20261129-r5/results.json --output <new-summary.json>`. Do not restart baseline20: every question is locked. Any fresh native development run must use the preselected development_check40 cohort and pass a new registry/journal preflight.
