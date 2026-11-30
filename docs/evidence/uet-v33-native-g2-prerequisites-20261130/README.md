# Native G2 prerequisite checkpoint ? 30 November 2026

> **Superseded checkpoint:** This is the pre-run snapshot. The original 12-question G2 diagnostic was later completed once; the final score, accounting, decision, videos and retained evidence are documented in [the completed G2 report](../uet-v33-g2-diagnostic-20261130/README.md). The earlier `0/12` state below is historical and its failure receipts remain unchanged.

This checkpoint prepares the existing, predeclared 12-turn G2 diagnostic. It does not change the production runtime, question bank, retrieval profile, generation mode, model, validation rules, or provider quota. No G2 question or provider request has been sent. Held-out40 remains closed.

## Clean CI

The explicitly requested SHA `4fb63fca20a9833bd30b33b187f5bf70ae39dc82` has a failed clean-CI run: all four test-matrix jobs failed while package and container jobs passed. Detailed logs were not available to this observer, so this receipt does not invent the failure cause. A committed unit-test isolation correction at descendant `29c71e83b53ff127a4e7911ae1a996110cc719ca` passes all six current CI jobs (four test jobs, package, container) in run 46293625411. The correction makes the CDP transport a test double in the unit test; the production runtime is unchanged. We use the corrected, CI-tested descendant for the G2 source snapshot. The exact `4fb63fc` run remains recorded as failure and is not described as green. See [CI receipt](ci-status.json).

## Browser and recording

The first sandbox-launched Chrome attempt exited after a GPU-process failure and produced zero questions/calls. A new isolated Chrome process was then launched with the existing headless flags and the remote-debugging bind restricted to `127.0.0.1`. A fresh `/json` target probe and an actual sandbox CDP attachment succeeded. Actual Chrome screenshots produced an MP4 at 10 FPS; 18 frames encoded and 18 decoded, 50,802 bytes, SHA-256 `e90dfb869c7515627fd9007f50653370833fb3399a75e2eea16a6cef8c7729dc`. It is local and Git-ignored; it shows the no-inference preflight only, not admissions quality. Full recording metadata, target identifiers and screenshot hash are in [browser receipt](browser-target-and-video.json). The MP4 is retained pending owner review.

## Locks, quota and entitlement

A fresh preflight checks the 12 frozen G2 question digests against the canonical lock registry and all 135 retained journals: all 12 are unique and unasked, all 135 previous journal hashes match, and the registry SHA is unchanged. The bank, G2 segment files and frozen Lite index match their commitments. No question text or gold is placed in the receipt. See [lock receipt](question-lock-preflight.json).

The actual configured Gemini state databases pass SQLite integrity checks. Immediately before the preparation checkpoint, local quota showed 24 reservations for the current Pacific quota day, zero requests in the preceding minute, zero input tokens in that minute, zero leases, an unchanged 15 RPM/250,000 input TPM/300 RPD local policy and a healthy circuit with no cooldown or probe lease. The recovery ledger is still 24 questions/16 provider calls; quota and circuit counters were not reset. The native harness repeats its read-only quota/circuit preflight before sending each segment and enforces one in-flight request with no retry or fallback. See [quota receipt](provider-quota-preflight.json).

The latest Free Tier values and owner authorization are from the owner-reported existing Gemini project: 15 RPM, 250,000 input TPM and 500 RPD, Billing off, displayed use 3/15 RPM, 4.93K/250K TPM and 0/500 RPD; the display time window was not supplied. Current authenticated dashboard state cannot be independently accessed here. This evidence is explicitly marked owner-reported, not independently verified; the existing predeclared protocol accepts this basis for the original G2 diagnostic. No request to the provider, key disclosure, billing change, or quota reset was made for this checkpoint.

## Independent hosting and persistent-store policy check

Official policies were checked as separate backend and state-storage constraints. Render Free loses local files on restart/redeploy/spindown and does not support persistent disks; Koyeb's 512 MB/0.1 vCPU free instance cannot use volumes. Upstash documents a $0 tier with a 250 MB database, 10 GB monthly bandwidth and 500,000 monthly commands, and its REST API supports transactions and Lua. A short Lua `EVAL` is appropriate for an atomic conditional quota reservation; a pipeline is not atomic. Vercel Hobby remains a static frontend candidate. These statements verify only published terms: no owner backend/KV account is connected, no external credentials are available, no resource was created, and no integration or real-host restart/security test was performed. Thus H1/H2 remain open and no remote adapter was written. See [hosting-policy receipt](hosting-policy-verification.json).

## State and next action

The requirements for the original G2 diagnostic are documented as satisfied under the v3.3 protocol's accepted owner-reported entitlement basis. Before each segment, re-run the immutable source/case and lock checks and inspect quota/circuit without resetting them. Run only the original G2 questions on the frozen `uet-lite-bm25` / `natural_grounded` candidate, count questions and actual provider calls separately, retain all errors and video, and never resend an attempted question. If a failure stops a segment, continue only genuinely unattempted scheduled turns after checking the stored failure/cooldown; never resume a failed question. Do not open G3/R readiness or held-out40 until its gates authorize it.

The project remains `LOCAL_MVP`, **NOT DONE**. Public HTTPS inference, production security, remote durable state and final quality acceptance are not established.
