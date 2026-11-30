# Original G2 diagnostic — 30 November 2026

This report supersedes the preparation checkpoint in docs/evidence/uet-v33-native-g2-prerequisites-20261130/README.md, which accurately recorded 0/12 before collection. Its failure receipts remain intact. The original G2 diagnostic is now complete: **12/12 scheduled questions attempted once**, on the frozen uet-lite-bm25 / natural_grounded candidate from CI-tested source 29c71e83. No question was retried, no provider fallback or transport retry occurred, and no quota or circuit counter was reset.

## Outcome and candidate decision

**REJECT this candidate for Readiness.** Four of ten answerable turns returned complete, cited answers (4/10; strict full pass 6/12 including two safe policy responses). Four answerable generations were rejected by validation with HTTP 502; the final drafts contained the required facts, but the application delivered no answer. Two answerable turns falsely abstained: CN11 context was not carried into its follow-up, and the exact CN12 threshold row was absent from retrieved and packed evidence. The two unanswerable or policy turns returned safe, useful responses (2/2). Do not start Readiness/G3/R or held-out40: all three technical groups are consumed and the frozen candidate misses the quality gate. Keep it only as the rollback/reference candidate.

The last generated drafts for all four validation-rejected turns were source-supported and complete. That generation-layer result does not change their end-to-end failures. The per-question decisions, frozen facts, evidence witnesses, retrieval/packing checks, citations and latency are in [the scorecard](scorecard.json). The frozen rubric is unchanged (SHA-256 8234bd8799d1c85e18d8b832b08a585e251b474a8d04d0358cff0529fdc73009).

## Provider, latency and quotas

The collector reserved 12 questions and logged **13 successful provider calls**, including one allowed validation repair for five turns; four repairs ended in validation rejection. There were **0 provider transport failures**, 0 retries and 0 fallback calls. Local server-request p50 was **1.198s**, nearest-rank p95 **5.575s** across all 12 attempts. Provider-stage p50/p95 were **1.352s / 1.758s** across 13 calls. The collector measures request handling from HTTP receipt to response; full user click-to-render latency was not separately timed. Four validation errors remain in every end-to-end denominator.

The local guard stayed at 300 requests/day, one in flight and zero provider retries; the live database was never reset. After collection, 37 reservations remain in the Pacific quota day, 0 occurred in the last minute and 0 leases remain active. Quota and circuit SQLite integrity are ok, with no active cooldown or probe lease. Free Tier entitlement remains based on the owner's existing report; an authenticated current dashboard was not available here.

## Browser and retained evidence

Each segment had an immediate read-only preflight for the dedicated Chrome process, loopback CDP page, fixed local quota/circuit state, canonical lock registry and all retained journals. The three admissions-browser videos each have matching encoded/decoded frame counts and pass byte-size/SHA checks. Each MP4 is retained locally under its matching .local_artifacts/uet-recovery-v33-g2-20261129-sN/videos/web-session.mp4 path and excluded from Git. **All three videos are pending owner review and must remain until the owner explicitly confirms review.** Full duration, frame count, FPS, size and SHA-256 are in [video metadata](videos/metadata.json); actual screenshots, recorder metadata and complete answers/evidence/citation/HTTP/provider traces are retained under [raw segment evidence](raw/).

The canonical lock registry now contains exactly the 12 new digests, each linked to one of three retained four-turn journals. All 135 pre-existing journal hashes remain unchanged. Frozen bank, rubric, Lite index, schedule and held-out isolation were preserved. See [registry/journal reconciliation](integrity/registry-and-journal-reconciliation.json), [provider accounting](provider-accounting.json), [per-segment preflight receipts](preflight/) and the bound [candidate/runtime control](control.json).

## Effort, hosting and current state

The phase remains within its original **20-hour** wall-time cap; the ledger preserves the conservative wall upper bound and machine-verified G2 execution time. No explicit pause/sleep interval was recorded during this diagnostic. Exact human active effort is not inferred from elapsed wall time, and unclassified intervals remain inside the bound.

Published free-host and persistent-KV policies remain independently documented in the prerequisite report. No eligible owner backend/KV allocation is connected, no resource or account was created, and no remote adapter was written. H1-H3, T6 Readiness, held-out40 and public HTTPS inference remain unverified. The product remains **LOCAL_MVP — NOT DONE**.
