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

## Next work

1. Bounded remediation and baseline evidence were committed/pushed as 69bd4656; all six CI jobs passed: https://github.com/trbk07/campusai-university-rag/actions/runs/46226748964. The HTTP boundary tests, migration/support audit and subsequent development evidence remain pending commit.
2. Development_check40 STOPPED after28/40 on fifth provider failure. Latest leaf .local_artifacts/uet-dev40-20261129-r5/results.json; journal evaluation/uet-dev40-20261129-r5/attempts.sqlite3. Review:20/28 complete collected answers,22 HTTP200, five provider503, one validation502, two incomplete delivered answers; remaining12 NOT_RUN. Known-gold recall26/28, packing27/28, emitted citations27/27 supported. Keep all28 locks and all five videos. No full-cohort/final score. Further live collection deferred due repeated provider failures. After a serving change, do not resume or pool a new-candidate suffix. See benchmarks/uet/results/native-dev40-20261129/README.md.
3. Review the fresh development responses. Respect the two-improvement budget and do not enter endless tuning. Optional buffer has eight genuinely unasked turns, not twenty.
4. New offline public components: src/campusai/deployment/uet_admission.py (durable client/global rolling-minute and UTC daily caps), uet_ingress.py (trusted single proxy, exact HTTPS Host/origin, CORS) and scripts/operations/uet_public.py (guarded WSGI factory).33 boundary tests passed. These components are not yet wired to a production server or deployed TLS. Existing private container entrypoint remains unchanged. Full current-tree regression passed3490 tests in34.42s; docs/evidence/uet-validation-20261129/public-offline-tests.xml. Focused setup initially hit the default Temp ACL; workspace basetemp rerun passed33 tests. After these new serving modules, do not pool further native responses with the earlier diagnostic. Complete production transport/container evidence before final freeze. Run held-out40 once only after freeze; never tune from its outputs.
5. Hosting remains unresolved: owner has no authenticated Vercel account or eligible free backend allocation. No purchases, upgrades, paid fallback, quota resets, notebook hosting or production tunnels. Continue independent local work; never claim a static page is a live inference demo.

## Recordings and cleanup

Old114.79-second pilot MP4 was deleted after explicit review/deletion authorization; compact audit evidence remains. Owner reviewed r2/r3/r4 baseline videos and complained about provider-unavailable messages; retain them because no separate deletion instruction for these three was received. `owner-review.json` records this feedback.

New r5 video is `.local_artifacts/uet-baseline20-20261129-r5/videos/web-session.mp4`,381.25seconds (6m21s), SHA256 `b8b3291b40c67f6e483c981ff0c7b6b8ef0df966aab46131e2c46e449977a074`. It contains the remaining16 baseline turns before remediation, both errors and successes, with12-second answer and8-second source holds. Owner review pending. New validation-fixture video is `.local_artifacts/uet-ui-validation-20261129/videos/web-session.mp4`; controlled fixtures, not admissions accuracy. Preserve screenshots/traces/manifests after eventual authorized video cleanup. MP4s remain Git-ignored.

## Environment precautions

Use `.venv/Scripts/python.exe` and `PYTHONIOENCODING=utf-8`. Run `pytest tests`, not unrestricted collection. Use existing ignored credentials through `python -m scripts.operations.with_gemini_key ...`; never print keys. Native collector fixes Gemini3.5flashlite, timeout60s, retries0, maxinflight1, existing quota/circuit paths and no fallback. Chrome is `C:/Program Files/Google/Chrome/Application/chrome.exe`; approved elevated local execution avoids sandbox GPU failure. Exact read ACL grants exist for the index and older state; do not reset ACLs recursively.

Commit/push only origin `trbk07/campusai-university-rag`; preserve Truong Bao Kien / trbaokien@gmail.com and fetch-only legacy remote. `.git` writes require approved elevation. Do not stage/revert pre-existing `src/campusai/retrieval/identity_anchors.py` or `tests/test_identity_vocabulary_cache.py`. Keep root plan.md tracked. English repository docs; preserve Vietnamese product/evidence wording.
