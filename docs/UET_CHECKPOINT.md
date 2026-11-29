# CampusAI continuation checkpoint

Updated 29 November 2026. This is a handoff, not a release acceptance report. Read root [plan.md](../plan.md), [AGENTS.md](../AGENTS.md) and [quality report](UET_FINAL_REPORT.md) before continuing. Tick completed bounded tasks in the plan as each finishes. The owner requested automatic conversation branching before 100 replies; no conversation-fork tool is exposed in this session, so branching has not been configured. Keep this handoff current across conversation changes.

## Current candidate and evidence

- Status: `LOCAL_MVP`; goal active, no final score or public HTTPS inference URL. Do not mark DONE.
- Historical pilot: 205 records; corpus `fb0ec46ef7abe7fe8fadc1c9c49202aa2effdeb61023c0ccf2e3bc09ba46dca3`.
- Latest source candidate: `configs/uet_index_release.json`, local `data/uet/index-release-reviewed-final-20261129`, 242 records, corpus `f6a4aa2deb00b8946d5e5ab4058dc75c40c8dff5cada1bbc9e6b58566012b87d`. This is not the final evaluation candidate. Preserve earlier 237/239/242-record build snapshots as source-regression/rebuild evidence.
- Encoder remains BAAI/bge-m3 revision `5617a9f61b028005a4858fdac845db406aefb181`, 1,024 dimensions. No replacement embedding, paid provider or quota reset.
- Source regression: each 237/239/242-record candidate independently retained 19/19 answerable evidence hits and 1/1 corpus absence; no prediction pooling. Latest receipt: `benchmarks/uet/results/reviewed-source-diagnostic.json`. Full suite after conditions changes: 3,411 passed in 92.29 seconds; focused post-build check: 17/17. [Conditions audit](evidence/uet-conditions-20261129/source-audit.json).
- `c6af3203`: all six [CI jobs](https://github.com/trbk07/campusai-university-rag/actions/runs/46218774860) passed. New conditions-phase commit/CI must be checked independently.

## Next authorized work

1. Cross-page award conditions and four programme pilot footnotes are now represented in six records with page-specific fragments. Source metadata covers 15 documents, including 11 source-declared publication dates. Historical methods/tuition/procedures coverage and four publication dates remain gaps. Conflicting application dates stay quarantined; scholarship membership is conditional. Do not extend source work endlessly instead of authoring the 80/40 bank.
2. Freeze the planned 80 dev / 40 test turns with fact/intent-family and whole-conversation separation. Prior retrieval diagnostics and the four native pilot facts are development exposure. Disclose same-agent authoring/scoring; do not claim independent blind review. No held-out tuning.
3. Run BM25/dense/hybrid ablations and permitted preselected native development cohorts under the roadmap budgets and locks. Freeze the final candidate before the one-time 40-turn test. Do not merge candidate predictions into a score.
4. Complete public admission/rate/daily-budget controls, ingress trust and isolation, then the deployment gates in plan order. Static Vercel build/deployment follows the quality gate. Hosting still requires an authenticated owner account and an eligible free backend allocation. No upgrade, payment, purchase, production tunnel or notebook hosting.

## Question locks and recordings

Before any live evaluation request, read `evaluation/results/campusai_100_remediation_20261103/results.json` and all retained attempt journals. Every attempted question remains locked, including failed, interrupted and provider-error attempts. Never automatically repeat Golden100 or the native pilot questions. Offline development retrieval/replay is permitted without provider calls. The source phase made no live requests and changed no locks.

The actual native pilot video is `.local_artifacts/uet-native-20261129-r2/videos/web-session.mp4`, 114.79 seconds, SHA-256 `8c9e0282d41a7af48cc5544fc4b6ed0a0a47ad86345e2df0ad6d19e054d9bff3`. Three supported answers and one absence response were observed; this is not final accuracy. The owner reviewed only the earlier fast fixture video and complained it was too fast and mostly showed refusals. The slower native recording remains pending review and must not be deleted. Keep all browser recordings local and excluded from Git; keep screenshots, traces and compact receipts. Review does not require resending questions.

The latest UI fixture passed 32/32 checks, zero provider calls: `.local_artifacts/uet-ui-fragments-20261129-r2`, with a 2.20-second test video retained pending review. This is a fast automated regression, not a readable inference demo. Its first attempt failed before HTTP requests because sandboxed Chrome's GPU process could not start; the elevated local rerun passed. Report assets are in `docs/evidence/uet-conditions-20261129/`. Never treat this fixture recording as admissions accuracy. No live evaluation question was sent in this phase.

## Environment and repository precautions

Use `.venv/Scripts/python.exe`; system Python lacks project dependencies and default uv cache initialization is currently blocked. Set `PYTHONIOENCODING=utf-8` for Vietnamese output. For existing credentials use `python -m scripts.operations.with_gemini_key <module> ...`; do not print credential values. Preserve the existing Gemini Free Tier profile, no-retry setting and durable quota state. Some old artifacts are readable only through the approved elevated identity; newly created files can be readable only in the ordinary sandbox. Do not broadly change ACLs.

Commit/push only canonical `origin` (`trbk07/campusai-university-rag`). Preserve Truong Bao Kien / trbaokien@gmail.com and fetch-only legacy remote. Do not sweep pre-existing `src/campusai/retrieval/identity_anchors.py` or untracked `tests/test_identity_vocabulary_cache.py` into UET commits. They predate this phase and lack a reviewed performance justification. Preserve root `plan.md`, historical artifacts, indexes and journals. Repository docs are English; product/source Vietnamese stays intact.
