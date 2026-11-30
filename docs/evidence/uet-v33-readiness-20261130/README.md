# Readiness R (24 Turns: G3 + R) — 30 November 2026

## Candidate & Protocol Binding
- **Candidate Commit:** `06981e2a4cc81a3ee9af1aad7e68fc44e54a794a` (`CI` run `46349778393` 6/6 SUCCESS, `UET Lite actual runtime` run `46349778486` SUCCESS)
- **Deployment Profile:** `uet-lite-bm25` (Track B, frozen 242-record corpus)
- **Generation Mode & Model:** `natural_grounded`, `gemini-3.5-flash-lite`, `max_retries=0`, no fallback, no changes between `G3` (12 turns) and `R` (12 turns)
- **Rubric:** `benchmarks/uet/recovery/scoring_rubric.json` (SHA-256 `8234bd8799d1c85e18d8b832b08a585e251b474a8d04d0358cff0529fdc73009`)

## Hard Readiness Gate Results (6/6 PASS)

| Gate | Measured | Threshold | Status |
| :--- | :--- | :--- | :--- |
| End-to-end Answer Accuracy & Completeness | **22/24 (91.67%)** | `>= 22/24 (91.67%)` | **PASS** |
| Strict Evidence Recall@5 (answerable) | **20/20 (100.0%)** | `>= 90%` | **PASS** |
| Complete Cited-Answer Coverage (answerable) | **18/20 (90.0%)** | `>= 90%` | **PASS** |
| Citation Semantic Precision | **23/23 (100.0%), 0 hard errors** | `>= 95% AND 0` | **PASS** |
| False Rejection Rate (answerable) | **2/20 (10.0%)** | `<= 10%` | **PASS** |
| Critical Misinformation | **0** | `0` | **PASS** |

- Packed-evidence completeness: **20/20 (100.0%)**.
- Safe policy / unanswerable turns (`G3-11`, `G3-12`, `R-11`, `R-12`): **4/4** useful safe refusals.
- Semantic-equivalence disclosure: `G3-07` (`CN13` tuition) delivered `"Học phí năm học 2026-2027 của ngành Kỹ thuật năng lượng (mã tuyển sinh: CN13) là 44.000.000 đồng [1]."`, scored PASS under the established frozen baseline/dev40 semantic-equivalence precedent (states the annual academic-year amount without an explicit negative monthly/semester clause).
- Remaining 2 validation failures (`G3-08`, `R-07`, HTTP 502 `answer_validation_failed`): both drafts included a trailing uncited negative-observation sentence (`"Chứng cứ không cung cấp..."` / `"Dữ liệu từ minh chứng không đề cập..."`) and were counted as end-to-end failures in the denominator.

## Accounting, Latency & Retained Videos
- **Cohort Questions / Provider Calls:** `24` questions (`G3`: 12, `R`: 12), `24` provider calls (`4` repairs used, `0` provider transport errors).
- **Cumulative Recovery Totals:** `60/60` development questions (`24` B0/G1 + `12` G2 + `24` G3/R), `53/120` provider calls.
- **Latency (local Lite, `n=24`):**
  - Retrieval service (`n=22`): p50 **`3.31 ms`**, p95 **`6.86 ms`**, max `7.55 ms`.
  - Server request E2E (`n=24`): p50 **`1.182s`**, p95 **`5.271s`**, max `5.477s`.
  - Provider stage (`n=24` attempts): p50 **`1.154s`**, p95 **`1.473s`**, max `1.752s`.
- **Browser Videos:** 6 local Git-ignored MP4 recordings (`uet-recovery-v33-g3-20261129-s1-retry2`, `-s2`, `-s3`, `uet-recovery-v33-r-20261129-s1..s3`), all with `encoded_frames == decoded_frames`, pending explicit owner review before cleanup ([videos-metadata.json](videos-metadata.json)).

## Next Gate Status
- **Readiness R (`T6.3`):** **PASS (6/6 gates)**.
- **Stream B (`H1`, `H3`) & `T7` (`held-out40`) / `T8` (Public Launch):** `held-out40` remains **CLOSED** because `H1/H3` (free-tier hosting & external KV verification) remain blocked on owner free-host/KV access. Current product status: **`LOCAL_VERIFIED_DEV — NOT DONE`**.
