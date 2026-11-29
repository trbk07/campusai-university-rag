# UET v3.3 prerequisite repair - 29 November 2026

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
