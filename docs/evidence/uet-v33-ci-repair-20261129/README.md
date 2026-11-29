# UET v3.3 prerequisite repair - 29 November 2026

## Latest verified milestone - 30 November 2026 (Asia/Bangkok)

Clean CI `46286806679` at `b254df4f` passed all four test jobs plus package/container. [Run receipt](ci-clean-b254df4f.json). The earlier four-job failure mechanism is fixed. Actual Lite runtime `46286806736` also passed: 0.3454 seconds startup, process RSS/peak 40,050,688 bytes, cgroup charged peak 28,700,672 bytes, 512 MiB/one CPU, no dense/GPU packages/modules, nonroot and read-only. [Measurements and limitations](../uet-lite-runtime/README.md). Current context source requires a fresh CI/runtime check; no old candidate acceptance is transferred.

G2 now distinguishes one academic year from comparisons and limits referents to two recent user turns, with explicit switches and no assistant facts or old factual prose. **33 context cases** pass. **24 additional generic guard controls** pass across new synthetic values, programme codes and evidence IDs; guard production rules are unchanged. Dev80 remains **66/70**. Latest G3-only replay preserves **32/32** valid drafts and blocks **6/6** required controls, with eight provider failures N/A. Latest full local suite: **3,682 passed, 1 skipped in 92.89 seconds**, including preserved owner-local tests excluded from staging.

The initial context fixture/contract expectation and sandbox-temp failures are retained, as are two full-suite Windows early-close failures and the subsequent header-race failure. Waitress rejects oversized Content-Length and headers before reading trailing bytes; the test client could race the close and see TCP RST. Body-limit tests now send only the rejecting Content-Length and the header test fills the exact parser limit without trailing bytes. Actual oversized-body WSGI rejection and 413/431 assertions remain; runtime security limits are unchanged. No test skip or retry was added. [Experiment and error analysis](context-experiment.json), [full pass](full-complete.xml), [context/general controls](context-and-controls-final.xml), [transport pass](transport-exact-final.xml), [post-context dev80](../../../benchmarks/uet/results/uet-lite-bm25/dev80_context_scores.json), [post-context replay](offline-replay-context-g3-only.json).

T1 final accounting verifies all 25 original bank-file hashes, all 135 retained journal hashes and the unchanged registry. Held-out is checked only by byte hashes. Consumption remains **24 questions / 16 provider calls**, leaving **36 questions** split into 12 diagnostics and 24 same-candidate Readiness. [Integrity receipt](final-accounting-integrity.json). No new native/provider request, browser session, hosting/account mutation or video deletion. Native remains NOT_MET pending final-source checks, changed browser transport and current free entitlement. Held-out40 remains closed until T6 and H1-H3 all pass.

Official hosting/KV policies were checked independently; [sanitized evidence](hosting-policy-preflight.json). No backend/KV connection is available, remote atomic quota/circuit storage is not implemented, and no real-host restart/security or public inference acceptance is claimed. Local SQLite repair accounting remains a distinct passing test. The project is not DONE.

The sections below retain the earlier checkpoint and intermediate failures.

## Baseline and diagnosis

Exact source `26e175c88d8880187929879c6675fd6de97a8df9`, CI run `46281686748`: four test jobs failed in the offline test step; package/container jobs passed. Run/job log download returned HTTP 403 and JUnit download HTTP 401. The four retained annotations expose only exit code 1; original CI tracebacks were not accessible. A clean-environment reproduction confirms `FileNotFoundError` because the historical-replay integration test reads ignored workstation `.local_artifacts`. The prior local full pass did not test a clean checkout. This identifies a concrete CI failure mechanism; confirmation on all four repaired matrix jobs is pending.

## Changes and fixed checks

- CI historical replay now revalidates all saved draft/record inputs in the committed audit artifact, without requiring private recordings or workstation directories. Missing retained inputs remain a hard failure for the explicitly invoked raw replay command; no test skip was added. Future CI failures emit tracebacks as readable check annotations.
- G3 replay decisions use only the production G3 guard. Legacy validation is a separate comparison. The negation control now uses a matching evidence ID, and the cross-row control includes both source rows. Opposing G3/legacy outcomes are directly tested. Original combined-validation receipt is retained unchanged.
- Bounded repair permits one extra generation only for response/validation errors, through the same client and its durable quota/circuit path. Provider overload, quota and timeout errors propagate without retry. The observer retains every generation/validation and actual transport attempt; one question and two actual mocked calls are reported separately. A real GeminiClient with mocked transport reserves both calls; reopening SQLite retains two reservations and a third call is blocked before transport.
- Lite uses the same frozen BM25 tokenizer, scoring, eligibility and RRF ordering; no new BM25 rule or corpus change. Encoder loading is conditional, the legacy query-service package export is lazy, and UET HTTP helpers avoid ingestion imports. Hybrid remains available and is still the default outside the explicit Lite profile.
- The original bank is byte-identical. B0/G1 consumed 24 questions and 16 provider calls. The owner-required remaining schedule is 12 natural-grounded diagnostics plus a single final-candidate Readiness R of 24 turns. All six original Readiness thresholds remain mandatory; no old score is pooled. All 36 fresh digests pass the registry and every retained journal. The collector rejects the current NOT_MET prerequisites and binds one candidate across both Readiness parts.

## Verified results and limitations

G3-only replay: 32/32 valid drafts preserved, 6/6 adversarial controls blocked, 8 provider-failure records N/A; 47 validator samples. Validator behavior only, not generation quality. Focused 64 passed; final local full 3,625 passed / 1 skipped, including preserved owner-local tests excluded from staging. Initial full run failures from moved hybrid mock targets and an ingress import were corrected; its JUnit is retained. Lite dev80 strict Recall@5: 66/70 (80 total questions), all returned ranks adjudicated by the existing common pool. Actual Linux-container startup/memory/import qualification and clean CI are pending. No new native question, provider request, browser session, video deletion, account creation or deployment occurred. Held-out40 remains unopened.

## Evidence

[G3-only replay](offline-replay-g3-only.json), [focused JUnit](focused-final.xml), [final full JUnit](full-final.xml), [initial failed full JUnit](full-tests.xml), [clean-environment traceback](clean-environment-reproduction.txt), [remaining-question lock preflight](remaining36-lock-preflight.json), [coverage audit](p0-coverage.json), [Lite dev80](../../../benchmarks/uet/results/uet-lite-bm25/dev80_scores.json), [remaining schedule](../../../benchmarks/uet/recovery/t6_remaining36.json).

## First actual Linux build

Run 46286540219 verified the frozen index, then failed before the runtime probe at the image-build step. Log download still returns HTTP 403. Inspection found that the existing allowlist-only `.dockerignore` excludes all three new Lite COPY inputs. The narrow fix includes those public inputs and makes build diagnostics readable in check annotations. This failed build consumed no native questions or provider calls and supplies no RAM/startup measurement. Receipt: [initial build failure](lite-initial-build-failure.json).

## Collection instrumentation and browser prerequisite (30 November 2026)

69 focused tests pass, including synthetic percentile, repair/call accounting, v3.3 path isolation and incomplete-cohort rejection. The initial test command hit a Windows temp permission error before fixtures; `collection-temp-permission.xml` is retained, and the passing run uses a workspace-local temp directory (`collection-instrumentation.xml`).

Restricted-sandbox Chrome logs diagnosed GPU ACCESS_DENIED. The first escalation approval timed out without execution; its one permitted retry ran but used a relative profile path and failed startup (`browser-preflight-escalated.json`). The corrected absolute-path, escalated preflight passes CDP, screenshot and encoded/decoded video checks (`browser-preflight-absolute.json`, `browser-preflight.png`). Zero questions/provider calls. Video remains local at `.local_artifacts/uet-v33-browser-preflight-absolute-20261130/videos/web-session.mp4`, pending owner review. Browser security flags are unchanged. Native execution still waits for current-source clean CI/runtime, durable quota inspection and final lock preflight.

## Exact context candidate CI and execution outcome

Source `a75670a4d344d091075f27c81f7b77140d30f184` passes six CI jobs (`ci-clean-a75670a4.json`), and Lite runtime46289864120 (`lite-runtime-run-a75670a4.json`, raw annotations, metrics and container receipts). The canonical runtime receipt is updated without altering b254 evidence.

`native-preflight-a75670a4.json` binds owner-reported entitlement, durable quota/circuit and registry/all135 journals. Canonical Git bytes avoided archive autocrlf conversion and excluded owner changes; actual durable state was shared, never copied/reset. A preflight-only UTF-8 decoding issue was corrected before checking questions; no reservation or transport occurred.

Source/runtime/browser prerequisites passed, but two execution approval reviews timed out before process launch. `native-execution-blocker-a75670a4.json` retains zero-attempt accounting. T6.2 stays unchecked; original12 remains unasked. Latency, repair rate, completeness and false abstention are unmeasured,n=0. Protocol NOT_MET until host execution is available.

Two actual-process restart tests PASS (`quota-process-restart.xml`) for existing SQLite admission/provider/circuit, HMAC continuity and crash charging. RemoteKV/host restart/staging unverified. Per latest owner direction, verify actual free-host allocation before implementing RemoteKV. No account, inference, paid action, launch or video deletion.

Final crosschecks: `candidate-gate-crosscheck-a75670a4.json` verifies recorded dev80/guard input hashes, canonical source content and harmless newline conversions; `post-execution-blocker-integrity.json` verifies all135 journals and registry unchanged and both frozen bank commitments. No repeated native stage. The isolated canonical-source export and duplicated local credential were removed after retaining provenance. All video files remain local; the last process-test fixture directory was removed under approved elevated execution after checking its exact workspace path and absence of reparse points. All durable state and video files were preserved.

A later owner-reaffirmed launch request, after successful cleanup/commit execution, also timed out before process launch (`owner-continuation-launch.json`). Its source export and copied key were cleaned up; no native outputs/journals were created. `hosting-access-observation-20261130.json` separately records visible repository environments/deployments and host/KV environment-variable presence. None proves free-host eligibility. RemoteKV remains unimplemented until host verification, per owner instruction.

Follow-up83e43007 passes all six CI jobs in run46291454165 (`ci-followup-83e43007.json`), including the actual-process local restart tests. Runtime source/configuration diff from a75670a4 is empty. Final ledger upper-bound wall time is 6.8856h within20h, not an exact active-effort claim. Completion checkboxes stop at verified T1-T5/T6.1; diagnostics, hosting, readiness, held-out and release remain open.

## Verified execution-environment change

`browser-attachment-experiment.json` records the baseline, hypothesis, fixed zero-question checks, actual result and keep decision. Standalone unchanged-security Chrome can be attached from sandbox over loopback; actual video passes. The new harness option adds no dependency, provider request, production behavior or question retry.15 focused tests PASS. Original execution failures remain historical evidence; clean harness CI and immediate quota/all-journal locks precede original G2.
