# CampusAI UET quality and release report

Status on 29 November 2026: **LOCAL_MVP - NOT DONE.** Quality acceptance is incomplete and no public HTTPS inference endpoint exists. The contract remains root [plan.md](../plan.md); [checkpoint](UET_CHECKPOINT.md) records continuation constraints. Repository documentation describes measured results, not a production certification.

| Requirement | Actual evidence | Status |
| --- | --- | --- |
| Official sources |242 reviewed records,15-document catalog, physical PDF fragments/conditions,11 source-declared dates | Source regression verified; coverage gaps remain |
| Retrieval development | Original hybrid strict Recall@5 63/70 and packing 64/70; selected bounded variant known-witness coverage 66/70 and 68/70 | Four programme regressions; new union candidates unjudged; final gate unverified |
| Native baseline20 |11/20 complete responses;6 validation failures,2 provider failures,1 incomplete answer | Development baseline NOT MET |
| Post-baseline native development |28/40 collected;20 complete answers among28;5 provider failures,1 validation failure,2 incomplete delivered answers | STOPPED_SERVICE_ERROR;12 NOT_RUN; no full-cohort/final score |
| Held-out40 | Frozen before predictions; no held-out query has run | NOT RUN; do not tune on held-out |
| Read-only backend | Durable admission/ingress plus bounded Waitress/socket fixtures,50 focused passes/1 local skip | Local transport PASS; deployed safety unverified |
| Responsive UI |34 controlled Chrome checks, separate502 validation/503 provider / 429 quota states; native screenshots retained | Local fixture PASS; broad native mobile/public acceptance incomplete |
| Offline regression |3,519 tests PASS/1 local Windows symlink skip in 35.92 seconds, including legacy tests | PASS for this scope; no admissions accuracy inference |
| CI/container | `ff2b7546` passed all six jobs including static build, CPU container/public entrypoint and Compose fixtures | CI PASS; actual-index public container unverified |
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

The production candidate now includes pinned Waitress 3.0.2 with one process, four transport threads, one query slot, 32 connections/backlog, 8KiB headers, 16KiB body and 20-second idle channels. Real loopback socket fixtures verify 413/431 rejection, trusted-peer handling, busy 429 without charging, health responsiveness and cleanup. Encoder assets are preloaded before readiness/socket bind. A separate read-only public compose candidate preserves state and requires explicit host/origin/proxy/budget/index/model inputs; it has not run locally because Docker is unavailable.

The actual reviewed index and pinned BGE-M3 started once in 10.503 seconds with sampled peak/ready Windows working set 2,414,022,656 bytes (about 2.25 GiB). The provider constructor was mocked: zero provider calls, question requests or sockets. This is not a Linux/container/free-host capacity guarantee. [Raw startup receipt](evidence/uet-production-20261129/startup.json).

The static Vercel build reuses existing vanilla UI/design, requires an exact HTTPS backend origin, writes only three assets and retains source/output hashes outside its served directory. It rejects origin/path/collision violations and includes no secrets, model data or answers. Source packaging now allowlists UET entrypoints/configuration/build/docs. No Vercel project was created or deployed. [Fixture build manifest](evidence/uet-production-20261129/static-build.json) and [public runtime/deployment contract](UET_PUBLIC_RUNTIME.md).

Current final local checks: 50 focused production/build passes and 1 Windows symlink skip; 3,519 full repository passes and 1 skip in 35.92 seconds; 34/34 actual-Chrome fixture checks after API-origin wiring; JS syntax PASS. The symlink guard is part of the passing Linux CI suite; per-case CI artifacts were not independently downloaded. These are offline/fixture tests, including legacy/pre-existing identity tests, not admissions accuracy cases or a public cross-origin inference demo. [Phase receipt](evidence/uet-production-20261129/receipt.json), [full JUnit](evidence/uet-validation-20261129/production-final-offline-tests.xml), [current Chrome evidence](evidence/uet-production-20261129/results.json). Earlier 3,490/3,501-test receipts remain historical evidence.

Production-source CI: [ff2b7546 - all six jobs PASS](https://github.com/trbk07/campusai-university-rag/actions/runs/46232103983). Linux/Windows tests, static build, immutable packaging, CPU container/public entrypoint and Compose fixture checks succeeded. [CI receipt](evidence/uet-production-20261129/ci.json). Per-case CI artifacts required authentication and were not independently downloaded; this report relies on actual job/step conclusions and retained local JUnit for detailed local results. [Locally verified immutable bundle](evidence/uet-production-20261129/source-bundle.json) binds the exact source commit and ZIP hash. Three unchanged-text assets retain measured CRLF bytes so checked-in source hashes match browser/build evidence. Current provider entitlement/reliability, persistent deployed volumes, TLS/firewall/proxy, Linux actual-index startup/memory and external desktop/mobile inference remain unverified. Public application ceilings must stay below verified current owner entitlement. Preserve canonical origin/Git identity and the fetch-only historical remote.

## Recordings and owner review

Every live measurement retains actual local browser video plus screenshots/HTTP traces and recording hashes. Videos are Git-ignored and have not been edited to remove failures. Answer holds are 12 seconds and expanded-source holds 8 seconds. [All five development video paths/hashes](../benchmarks/uet/results/native-dev40-20261129/README.md#local-recordings).

The old 114.79-second native pilot video was deleted after the owner explicitly confirmed review and requested deletion; its screenshots, trace and recording metadata remain in [pilot evidence](evidence/uet-native-20261129/). Baseline r2/r3/r4 were reviewed with negative availability feedback; retain these distinct videos because their deletion was not separately requested. The 6m21s baseline r5 and five new development recordings remain pending review. Controlled fixture recordings are labelled fixtures and are not inference demos. Current production-phase fixture video is `.local_artifacts/uet-ui-production-20261129/videos/web-session.mp4` (2.6 seconds at 5fps); it is a fast automated fixture recording, not an owner-facing inference demo. Its screenshot/trace/hash evidence is retained separately; do not delete pending owner review. No video is evidence of a public deployment.

## Hosting and remaining work

Earlier hosting preflight found no authenticated owner Vercel account or allocated free backend. The owner authorized assistance but has no existing account/host. Account verification/eligible free capacity and backend HTTPS access have not been supplied through this environment. No account upgrade, payment, purchased resource, production tunnel or notebook server was used. Historical provider/host terms in the roadmap must be rechecked before deployment; no free-capacity guarantee is claimed.

SEAS informed domain scoping, source provenance, retrieval evaluation, simple chat/citations and separated frontend/backend deployment. CampusAI keeps the existing Python/vanilla UI and BM25/BGE-M3/RRF stack; no SEAS branding or application code was copied. [Pinned reference](https://github.com/minhnguyent546/seas/tree/4229dc7c2e6301f88154587a5cd506d85cc3091e).

1. Resolve provider reliability and remaining completeness/validation defects within the existing bounded improvement budget; retain the best candidate and report NOT MET when gates cannot be established. Do not start new retrieval search or replay locked questions.
2. Verify the production candidate on Linux/container/host with persistent state and current entitlement, then freeze one candidate and evaluate held-out 40 once under its protocol only when prerequisites are met. Never tune from those outputs.
3. Obtain eligible owner hosting, deploy Vercel plus HTTPS backend only after quality/security gates, verify real external inference and publish the actual URL/demo. No static page, fixture or local recording substitutes for this requirement.

Rollback: preserve historical commit `4eba88241c7fe4d2742d1c84d472ec0a3c59786c` and separate source/index snapshots. No final release tag, deployed digest, final accuracy score or DONE claim exists.
