# CampusAI continuation checkpoint

Updated 29 November 2026. Read root [plan.md](../plan.md) and [AGENTS.md](../AGENTS.md). Status: **LOCAL_MVP, NOT DONE**. No final held-out score or public HTTPS inference deployment. Keep bounded completion boxes current. No conversation-fork tool is exposed; automatic branching before 100 replies has not been configured.

## Current evidence

- Source candidate: `configs/uet_index_release.json`, `data/uet/index-release-reviewed-final-20261129`, 242 records, corpus `f6a4aa2deb00b8946d5e5ab4058dc75c40c8dff5cada1bbc9e6b58566012b87d`. Preserve pilot and intermediate snapshots.
- Real BAAI/bge-m3 revision `5617a9f61b028005a4858fdac845db406aefb181`, 1024 dimensions, local pinned assets. No replacement encoder.
- Frozen 80/40 bank and preselected native cohorts in `benchmarks/uet/`. Same-agent authoring and scoring, not blind/human review. No held-out query has run. Twelve dev turns are offline-only; buffer_max20 has only eight eligible turns.
- Native baseline20 is COMPLETE: 20/20 attempted once on identical serving hashes across r2-r5. 11/20 complete delivered responses, 8/17 complete cited answers, 17/17 complete evidence at five and packed, 9/9 supported emitted citation cards. Six validator failures were mislabelled provider unavailable, two provider transport errors, one incomplete scholarship answer. Do not substitute saved drafts for delivered answers.
- [Completed baseline](../benchmarks/uet/results/native-baseline-20261129/README.md), completed-summary.json and semantic-review.json retain all denominators. r5 leaf: `.local_artifacts/uet-baseline20-20261129-r5/results.json`; journal `evaluation/uet-baseline20-20261129-r5/attempts.sqlite3`. Baseline is closed: never resume/restart it.
- Baseline locks: all 20 have one retained attempt. Preselected development_check40 is fresh against the canonical registry and 117 journals; repeat preflight immediately before live calls. Receipt: `docs/evidence/uet-baseline-20261129/completed-lock-audit.json`.
- Historical offline ablation: BM25 62/70, dense 61/70, hybrid 63/70 strict Recall@5, serving packing64/70. Preserve original qrels/raw ranks.

## Bounded changes after baseline

Two generic groups were changed: (1) source eligibility/shared conditions, (2) generator/validator source-year and fragment contract. Three bounded offline eligibility variants were compared; no further retrieval search in this phase. Selected variant: `benchmarks/uet/results/eligibility-explicit-20261129/`. Known-witness serving Recall@5 66/70, packing68/70. Four programme top-five regressions remain; these are conservative existing-witness coverage figures, not fully adjudicated new MRR/nDCG. Retain all variant ranks.

Generator receives admission_year and physical fragments. Explicit year phrases bind to the same cited record; other numbers still need exact quotes. Multiple fragment quotes from one record are accepted, fabricated fragment joins and multi-record numeric claims rejected. Offline replay of 17 unchanged baseline drafts recovers four year-only failures; CN18 and 2022 CN8 remain rejected. This is not a new native score.

HTTP502 `answer_validation_failed` now differs from provider503 and quota429 in Vietnamese UI. Actual Chrome fixture passed34/34 with zero provider calls. Serving explicitly pins `CAMPUSAI_MULTI_PROVIDER=false`; optional workstation credentials cannot activate SmartAIRouter. Native receipts now include serving bootstrap and encoder-asset hashes. Full offline suite passed3457 tests in34.93s; evidence `docs/evidence/uet-validation-20261129/`. This includes legacy tests and the pre-existing identity-cache test, not admissions accuracy cases.

## Production/static candidate phase

- Current tree adds pinned Waitress 3.0.2, single-process bounded sockets, startup real-encoder preload, one public query slot, exposed Retry-After and SIGTERM cleanup. Separate public compose is not deployed.
- Local results: 50 focused PASS/1 Windows symlink skip; 3,519 full offline PASS/1 skip in 35.92 seconds; 34/34 current Chrome fixture checks; Node syntax and nondeployed static build PASS. No provider calls or fresh evaluation questions in this phase. Evidence: `docs/evidence/uet-production-20261129/` and final JUnit in the validation directory.
- Actual reviewed-index/BGE-M3 startup: 10.503 seconds and 2,414,022,656 bytes sampled peak/ready Windows working set. Fixture provider, no sockets; not Linux/container capacity evidence.
- Static Vercel config requires exact `CAMPUSAI_API_ORIGIN`; builder retains only existing UI and rejects invalid origins/output escape/collisions. Packaging includes required UET entrypoints/configs/docs. No Vercel account/token/backend was provisioned.
- Prior bc6ef513 CI also passed all six jobs: https://github.com/trbk07/campusai-university-rag/actions/runs/46230076415. Production-source commit `ff2b7546` is pushed to canonical origin; immutable source bundle verified and all six CI jobs PASS: https://github.com/trbk07/campusai-university-rag/actions/runs/46232103983. Receipt: `docs/evidence/uet-production-20261129/ci.json`. Per-case CI artifact download required authentication; no per-case execution claim beyond job/step metadata. Preserve unrelated identity files outside staging.
- New fast fixture video: `.local_artifacts/uet-ui-production-20261129/videos/web-session.mp4`; retain until review authorization. It is not an inference demo. Older native videos remain retained under their existing review states.
- Do not resume the stopped 28-turn candidate on this changed runtime or pool predictions. No new retrieval variants, locked-question calls or held-out tuning.

## Static HTTPS/CORS fixture follow-up

- Completed 17/17 actual-Chrome checks with built static UI, separate loopback HTTPS origins/TLS proxy, real Waitress and public ingress/admission/UET adapter. Fixture encoder/provider only; no AI request, production quota, evaluation reservation or runtime-source change.
- Browser CDP accepted an ephemeral self-signed loopback certificate. This validates transport wiring/UX, not public certificates, hosting, model quality or external inference. Evidence: `docs/evidence/uet-static-https-20261129/`.
- Video `.local_artifacts/uet-static-https-20261129/videos/web-session.mp4` is 10.2 seconds and remains pending owner review. Compact trace/screenshots/manifests are retained; ephemeral fixture keys/state/profile/build output were removed after binding checks.
- ed6a7c4c documentation CI also completed successfully: https://github.com/trbk07/campusai-university-rag/actions/runs/46232556430. Production behavior is still ff2b7546; this follow-up adds only a test harness/evidence/docs.
- Offline review confirms five saved development 503 responses have provider-transport LLMProviderError records. Upstream HTTP status/body is not retained; do not label every application 503 as a proven upstream 503 overload. No evidence justifies another retrieval variant to address these transport failures.

## Next work

1. Historical source/evidence commits 69bd4656 and 8e599156 passed all six CI jobs. The documentation commit bc6ef513 also passed all six: https://github.com/trbk07/campusai-university-rag/actions/runs/46230076415. The production/static candidate phase above supersedes older transport status; its production source is committed/pushed as `ff2b7546` with all six CI jobs PASS. Preserve unrelated identity files outside staging.
2. Development_check40 STOPPED after28/40 on fifth provider failure. Latest leaf .local_artifacts/uet-dev40-20261129-r5/results.json; journal evaluation/uet-dev40-20261129-r5/attempts.sqlite3. Review:20/28 complete collected answers,22 HTTP200, five provider503, one validation502, two incomplete delivered answers; remaining12 NOT_RUN. Known-gold recall26/28, packing27/28, emitted citations27/27 supported. Keep all28 locks and all five videos. No full-cohort/final score. Further live collection deferred due repeated provider failures. After a serving change, do not resume or pool a new-candidate suffix. See benchmarks/uet/results/native-dev40-20261129/README.md.
3. Responses have been reviewed offline: the two deficits are missing SAT threshold and missing certificate conversion/conditions; no saved draft was passed off as an answer. Retrieval variant allowance is exhausted and repeated provider errors stop live continuation. Root plan permits offline review/replay of saved dev evidence; locks forbid new live resends. No post-dev generation fix was made here, and any later generic fix must stay within the two-fix allowance and have evidence; never tune on held-out. Optional buffer has eight genuinely unasked turns, not twenty.
4. Production transport and static-build implementation is locally verified as recorded above. Prior 33-boundary/3,490-test receipts remain historical. Immutable bundle and all six Linux/Windows/package/container CI jobs are verified for `ff2b7546`. Deployed TLS/proxy/persistence and current provider entitlement remain open; actual-index Windows startup is not container/host evidence. Do not mix native results across runtime changes. Freeze before a single held-out 40 run, only after prerequisites; never tune from its outputs.
5. Hosting remains unresolved: owner has no authenticated Vercel account or eligible free backend allocation. No purchases, upgrades, paid fallback, quota resets, notebook hosting or production tunnels. Continue independent local work; never claim a static page is a live inference demo.

## Recordings and cleanup

Old114.79-second pilot MP4 was deleted after explicit review/deletion authorization; compact audit evidence remains. Owner reviewed r2/r3/r4 baseline videos and complained about provider-unavailable messages; retain them because no separate deletion instruction for these three was received. `owner-review.json` records this feedback.

New r5 video is `.local_artifacts/uet-baseline20-20261129-r5/videos/web-session.mp4`,381.25seconds (6m21s), SHA256 `b8b3291b40c67f6e483c981ff0c7b6b8ef0df966aab46131e2c46e449977a074`. It contains the remaining16 baseline turns before remediation, both errors and successes, with12-second answer and8-second source holds. Owner review pending. New validation-fixture video is `.local_artifacts/uet-ui-validation-20261129/videos/web-session.mp4`; controlled fixtures, not admissions accuracy. Preserve screenshots/traces/manifests after eventual authorized video cleanup. MP4s remain Git-ignored.

## Environment precautions

Use `.venv/Scripts/python.exe` and `PYTHONIOENCODING=utf-8`. Run `pytest tests`, not unrestricted collection. Use existing ignored credentials through `python -m scripts.operations.with_gemini_key ...`; never print keys. Native collector fixes Gemini3.5flashlite, timeout60s, retries0, maxinflight1, existing quota/circuit paths and no fallback. Chrome is `C:/Program Files/Google/Chrome/Application/chrome.exe`; approved elevated local execution avoids sandbox GPU failure. Exact read ACL grants exist for the index and older state; do not reset ACLs recursively.

Commit/push only origin `trbk07/campusai-university-rag`; preserve Truong Bao Kien / trbaokien@gmail.com and fetch-only legacy remote. `.git` writes require approved elevation. Do not stage/revert pre-existing `src/campusai/retrieval/identity_anchors.py` or `tests/test_identity_vocabulary_cache.py`. Keep root plan.md tracked. English repository docs; preserve Vietnamese product/evidence wording.
