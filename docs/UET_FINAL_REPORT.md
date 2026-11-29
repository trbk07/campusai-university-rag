# CampusAI UET quality and release report

Status on 29 November 2026: **LOCAL_MVP ? NOT DONE.** Quality acceptance is incomplete and no public HTTPS inference endpoint exists. The contract remains root [plan.md](../plan.md); [checkpoint](UET_CHECKPOINT.md) records continuation constraints. Repository documentation describes measured results, not a production certification.

| Requirement | Actual evidence | Status |
| --- | --- | --- |
| Official sources |242 reviewed records,15-document catalog, physical PDF fragments/conditions,11 source-declared dates | Source regression verified; coverage gaps remain |
| Retrieval development | Original hybrid strict Recall@5 63/70 and packing 64/70; selected bounded variant known-witness coverage 66/70 and 68/70 | Four programme regressions; new union candidates unjudged; final gate unverified |
| Native baseline20 |11/20 complete responses;6 validation failures,2 provider failures,1 incomplete answer | Development baseline NOT MET |
| Post-baseline native development |28/40 collected;20 complete answers among28;5 provider failures,1 validation failure,2 incomplete delivered answers | STOPPED_SERVICE_ERROR;12 NOT_RUN; no full-cohort/final score |
| Held-out40 | Frozen before predictions; no held-out query has run | NOT RUN; do not tune on held-out |
| Read-only backend |13 HTTP boundary checks plus20 new durable-admission/trusted-ingress checks |33 offline checks PASS; production transport/deployed safety unverified |
| Responsive UI |34 controlled Chrome checks, separate502 validation/503 provider / 429 quota states; native screenshots retained | Local fixture PASS; broad native mobile/public acceptance incomplete |
| Offline regression |3,490 tests PASS in 34.42 seconds, including legacy tests | PASS for this scope; no admissions accuracy inference |
| CI/container |69bd4656 passed all six jobs including CPU container smoke | New boundary/evidence commit CI pending; actual-index public container unverified |
| Hosting | No authenticated owner Vercel account or eligible backend allocation available | BLOCKED_HOSTING |
| Public HTTPS inference / external smoke | No deployed endpoint or external-inference recording | NOT RUN |

## Native quality and provider feedback

The owner reviewed baseline r2/r3/r4 and reported that most visible responses were provider-unavailable messages. The full 20-turn baseline subsequently separated 6 validation failures from 2 actual provider transport failures. The old HTTP layer mislabelled validation errors. Current UI exposes validation 502 as a source-check failure and actual provider 503 as unavailable; it never displays a rejected draft as a supported answer. [Complete baseline and review](../benchmarks/uet/results/native-baseline-20261129/README.md).

Two bounded development-derived change groups exposed source-year/physical-fragment contracts and improved programme/subject eligibility with shared conditions. The model, actual BGE-M3, source snapshot and fixed-primary policy were retained. Offline replay of saved baseline drafts accepts four year-only failures, while fragment-crossing/multi-record numeric violations remain rejected. Replay is not a replacement native score.

The subsequent preselected 40-turn development cohort stopped after 28 fresh, single-attempt turns across five identical-candidate segments. Same-agent review finds 20 complete answers, 22 HTTP 200, 5 provider failures and 1 validation failure. Two HTTP 200 answers omit material qualifications: SAT per-programme threshold, and certificate-bonus conversion/conditions. CN7 also shows an unnecessary insufficient-information footer despite complete requested facts. All failures remain non-PASS;12 turns remain unattempted. Five service interruptions prevent a broad stability claim. Current local p50/p95 is4.50/9.74seconds for 28 attempts including errors/cold starts, not a public SLA.

Within collected turns, known-gold evidence is complete at five for 26/28 and packed for 27/28. All 27 emitted source cards support their emitted facts and have correct retained source coordinates; citation precision does not imply answer completeness. No unsupported critical delivered fact was observed in this partial sample. Programme/code/year/amount/method bindings were reviewed from saved responses and official source rows. Same-agent authoring/scoring is disclosed; this is neither blind nor independent qualification. The original source/witness judgments remain immutable.

[Partial development report](../benchmarks/uet/results/native-dev40-20261129/README.md) ? [Semantic review and per-group counts](../benchmarks/uet/results/native-dev40-20261129/partial28-semantic-review.json) ? [Raw summary](../benchmarks/uet/results/native-dev40-20261129/partial28-summary.json) ? [Lock audit](evidence/uet-dev40-20261129/partial28-lock-audit.json) ? [Browser screenshots/trace/recordings](evidence/uet-dev40-20261129/).

All 28 reservations are locked exactly once, including 5 provider errors and the validation failure. The remaining 12 questions were still fresh against the registry and 121 retained journals at final audit. No automatic retry, provider/model substitution, quota reset or held-out request was made. Do not pool baseline, partial development and later candidates. Further live collection is deferred while provider reliability is unresolved. After serving changes, continuation cannot silently append a different-candidate suffix.

## Sources, retrieval and migration

Current index: `data/uet/index-release-reviewed-final-20261129`; config `configs/uet_index_release.json`; corpus fingerprint `f6a4aa2deb00b8946d5e5ab4058dc75c40c8dff5cada1bbc9e6b58566012b87d`. Pinned BGE-M3 revision `5617a9f61b028005a4858fdac845db406aefb181`,1,024 dimensions. Historical pilot/intermediate snapshots remain available. Cross-page award restrictions and pilot footnotes retain physical fragments; fabricated joins are rejected. Missing source publication dates remain null.

[Source extraction/audit](evidence/uet-source-20261129/receipt.json) ? [Cross-page audit](evidence/uet-conditions-20261129/source-audit.json) ? [Update/reproduction guide](UET_DATA.md) ? [Active runtime/import boundary and support matrix](UET_MIGRATION.md).

The 80/40 bank has fact-family/whole-conversation separation, exact source spans, critical/version-sensitive flags and preselected native cohorts. Twelve dev turns are offline-only; optional buffer has only 8 eligible turns. [Protocol](../benchmarks/uet/README.md) ? [Frozen commitment](../benchmarks/uet/bank_commitment.json).

Original common-pool ablation: BM25 62/70, dense 61/70, hybrid 63/70 strict Recall@5; serving packing 64/70. The optional reranker was NOT RUN because pinned assets were unavailable. Three bounded eligibility variants used the remaining four-variant allowance. Selected known-witness serving coverage is66/70 and packing68/70. Newly retrieved union candidates remain unjudged, so these conservative witness results do not establish new adjudicated MRR/nDCG or a final retrieval PASS. No further retrieval-variant search is authorized in this phase. [Original scores](../benchmarks/uet/results/ablation/scores.json) ? [All four candidates](../benchmarks/uet/results/eligibility-explicit-20261129/witness-comparison.json).

## Backend boundaries and QA

The private UET path has bounded input/history/concurrency, server-owned source links, escaped rendering and no upload/delete/admin/metrics routes. The migration audit identifies retained legacy import coupling without claiming all legacy code was removed.

New public components add atomic SQLite client/global rolling-minute limits and explicit daily request caps, HMAC client identities, no refund after downstream failure, persistence across restart, clock-rollback protection and fail-closed storage/policy handling. Trusted-proxy ingress rejects direct/spoofed peers, requires an exact backend Host and HTTPS scheme, allows only the exact frontend origin, retains readable 429/Retry-After and keeps private health independent of inference capacity. A guarded WSGI factory wraps the unchanged private UET model/profile; it provisions no server or account.

These are offline components, not a deployed security gate. The private container's development server is unchanged and must not be exposed publicly. Current provider entitlement, persistent deployed volumes, TLS/firewall/proxy, production WSGI/request limits, actual-index memory/startup and external desktop/mobile tests remain unverified. Public application ceilings must be below current verified owner entitlement and account for other quota consumers. [Public runtime contract](UET_PUBLIC_RUNTIME.md).

Focused checks passed 33/33 in 0.71 seconds; full repository tests passed 3,490 in 34.42 seconds. Initial focused setup encountered a default temporary-directory ACL denial; the successful run used a new workspace basetemp and disabled pytest cache, without changing protected artifacts or ACLs. This full suite includes legacy/pre-existing tests and must not be presented as 3,490 admissions accuracy cases. [Validation receipt](evidence/uet-validation-20261129/public-admission-receipt.json) ? [Full JUnit](evidence/uet-validation-20261129/public-offline-tests.xml) ? [Controlled Chrome 34-check evidence](evidence/uet-validation-20261129/results.json).

Latest completed canonical CI: [69bd4656 ? all six jobs PASS](https://github.com/trbk07/campusai-university-rag/actions/runs/46226748964). This covers tests, packaging and CPU fixture container smoke, not actual public-index deployment. Preserve canonical origin/Git identity and the fetch-only historical remote.

## Recordings and owner review

Every live measurement retains actual local browser video plus screenshots/HTTP traces and recording hashes. Videos are Git-ignored and have not been edited to remove failures. Answer holds are 12 seconds and expanded-source holds 8 seconds. [All five development video paths/hashes](../benchmarks/uet/results/native-dev40-20261129/README.md#local-recordings).

The old 114.79-second native pilot video was deleted after the owner explicitly confirmed review and requested deletion; its screenshots, trace and recording metadata remain in [pilot evidence](evidence/uet-native-20261129/). Baseline r2/r3/r4 were reviewed with negative availability feedback; retain these distinct videos because their deletion was not separately requested. The 6m21s baseline r5 and five new development recordings remain pending review. Controlled fixture recordings are labelled fixtures and are not inference demos. No video is evidence of a public deployment.

## Hosting and remaining work

Earlier hosting preflight found no authenticated owner Vercel account or allocated free backend. The owner authorized assistance but has no existing account/host. Account verification/eligible free capacity and backend HTTPS access have not been supplied through this environment. No account upgrade, payment, purchased resource, production tunnel or notebook server was used. Historical provider/host terms in the roadmap must be rechecked before deployment; no free-capacity guarantee is claimed.

SEAS informed domain scoping, source provenance, retrieval evaluation, simple chat/citations and separated frontend/backend deployment. CampusAI keeps the existing Python/vanilla UI and BM25/BGE-M3/RRF stack; no SEAS branding or application code was copied. [Pinned reference](https://github.com/minhnguyent546/seas/tree/4229dc7c2e6301f88154587a5cd506d85cc3091e).

1. Resolve provider reliability and remaining completeness/validation defects within the existing bounded improvement budget; retain the best candidate and report NOT MET when gates cannot be established. Do not start new retrieval search or replay locked questions.
2. Complete production transport/container/persistence and current-entitlement evidence, then freeze one candidate and evaluate held-out 40 once under its protocol. Never tune from those outputs.
3. Obtain eligible owner hosting, deploy Vercel plus HTTPS backend only after quality/security gates, verify real external inference and publish the actual URL/demo. No static page, fixture or local recording substitutes for this requirement.

Rollback: preserve historical commit `4eba88241c7fe4d2742d1c84d472ec0a3c59786c` and separate source/index snapshots. No final release tag, deployed digest, final accuracy score or DONE claim exists.
