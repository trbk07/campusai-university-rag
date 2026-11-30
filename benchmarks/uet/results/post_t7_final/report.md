# CampusAI UET Admissions — Post-`T7` Final Independent Validation Report

**Verdict:** **`PASS_6_OF_6`** (`6 / 6` Acceptance Gates passed at `100%` on the owner-authorized fresh independent blind cohort `post_t7_final`, advancing the candidate to `T8` Staging Parity & Public Launch Verification).

**Candidate Frozen at Tag `uet-post-t7-final`:**
- Base Git SHA: `9b18296b826068f43e5e27e8adab2c98d0dcc437` (manifest freeze commit `17f1361d`, tag `uet-post-t7-final`)
- CI / Runtime Parity: GitHub Actions CI `46438171162` (`6/6` PASS) · `UET Lite actual runtime` `46438171059` (PASS)
- Retrieval Profile: `uet-lite-bm25` (`uet-release-reviewed-source-candidate-20261129`, model `gemini-3.5-flash-lite`, `natural_grounded`)
- Frozen Manifest: [frozen_manifest.json](frozen_manifest.json) (SHA-256 `1bbf9aeab2df0eca8b669a66057adcfca8869a983f13b899c902e5cd824a1255`) · Scores JSON: [scores.json](scores.json)

---

## 1. Relationship to Frozen `T7` (`held-out40`) and Round 1 Diagnostic

- **Frozen `T7` (`held-out40`) remains unmodified and permanently locked (`40/40`):** The initial `held-out40` evaluation on `uet-pre-heldout` (`db720fb0`) scored `NOT_MET` (`4/6` gates: `34/40` E2E, `31/35` coverage; see [../final/report.md](../final/report.md)). Per Master Plan v3.3 and `AGENTS.md`, `held-out40` was **never tuned on or re-run**.
- **Owner Authorization (`A1`):** Following the `NOT_MET` verdict, the project owner authorized one bounded post-`T7` remediation cycle paired with fresh locked independent evaluation sets before opening `T8`.
- **Round 1 Diagnostic (`28ca4bff`, tag `uet-post-t7-eval`):** Executed 40 fresh independent turns ([../post_t7_independent/summary.json](../post_t7_independent/summary.json); `41` provider calls; `36` HTTP `200`, `3` HTTP `502`, `1` transient Gemini HTTP `503`), isolating 4 remaining validator/policy edge bugs fixed in Round 2 (`9b18296b`).
- **Round 2 Verification (`9b18296b`, tag `uet-post-t7-final`):** Verified `3720 passed, 1 skipped` in `pytest`, `32/32` historical valid drafts preserved + `6/6` negative controls blocked (`0` escapes) in `replay_uet_g3`, before executing the fresh 24-turn blind validation cohort `post_t7_final`.

---

## 2. Execution & Protocol Integrity (`post_t7_final`)

- All `24` turns (`20` answerable, `4` absence) in `benchmarks/uet/post_t7_final/questions.jsonl` passed `check_new_questions` preflight (`24/24` genuinely unasked) and ran **exactly once** across 3 sequential `HeadlessLocal` Chrome segments (`seg1`, `seg2`, `seg3` of 8 turns each) with zero question retries, zero edits between segments, and persisted SQLite question locks.
- **Total questions:** `24` · **Total provider calls:** `23` (`0` repairs triggered; Turn 21 `pt7f-n-2027-fee` cleanly abstained at the year gate with `0` provider calls in `0.002s`, and the remaining `23` turns used `1` provider call each) · **Provider transport errors:** `0` · **HTTP `502` validation failures:** `0`.
- **Retained Local Videos (Git-ignored):**
  - `seg1`: `.local_artifacts/uet-post-t7-final-20261130-seg1/videos/web-session.mp4` (`14,824,284` bytes, `1171` encoded/decoded frames, `117.08s`, SHA-256 `4f93623ab1066839323f12237990edcef39f98d29d755bd9f3aa27f76c4ae2a0`)
  - `seg2`: `.local_artifacts/uet-post-t7-final-20261130-seg2/videos/web-session.mp4` (`16,587,746` bytes, `1170` encoded/decoded frames, `116.95s`, SHA-256 `9484d879989f8818f06dcdc0b98f94486ba114fcd336e74ea04e858b5f837e0e`)
  - `seg3`: `.local_artifacts/uet-post-t7-final-20261130-seg3/videos/web-session.mp4` (`13,394,198` bytes, `1095` encoded/decoded frames, `109.44s`, SHA-256 `4ad74d9c1e37823f3f199c58421c1e4bc3511293357a12e70b175e2182796fbc`)

---

## 3. Six Acceptance Gates (`post_t7_final`)

| Gate | Requirement | Measured (`n/N`) | Rate | Status |
| :--- | :--- | :--- | :--- | :--- |
| 1. End-to-End Answer Accuracy | `>= 90%` | **`24 / 24`** | `100.00%` | **`PASS`** |
| 2. Strict Evidence Recall@5 (answerable) | `>= 90%` | **`20 / 20`** | `100.00%` | **`PASS`** |
| 3. Citation Semantic Precision | `>= 95%` AND `0` hard errors | **`25 / 25` (`0` hard errors)** | `100.00%` | **`PASS`** |
| 4. Complete Cited-Answer Coverage (answerable) | `>= 90%` | **`20 / 20`** | `100.00%` | **`PASS`** |
| 5. False Rejection Rate (answerable) | `<= 10%` | **`0 / 20`** | `0.00%` | **`PASS`** |
| 6. Critical Misinformation | `== 0` | **`0 / 24`** | `0` | **`PASS`** |

---

## 4. Seven-Group Breakdown (`post_t7_final`)

| Question Group | Turns | Answerable | E2E Passed | Recall@5 | Cited Coverage | False Rejection | Provider Calls |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `programmes` | 4 | 4 | 4 / 4 (`100%`) | 4 / 4 | 4 / 4 | 0 | 4 |
| `methods` | 4 | 4 | 4 / 4 (`100%`) | 4 / 4 | 4 / 4 | 0 | 4 |
| `scores` | 5 | 5 | 5 / 5 (`100%`) | 5 / 5 | 5 / 5 | 0 | 5 |
| `tuition_scholarships` | 3 | 3 | 3 / 3 (`100%`) | 3 / 3 | 3 / 3 | 0 | 3 |
| `procedures` | 2 | 2 | 2 / 2 (`100%`) | 2 / 2 | 2 / 2 | 0 | 2 |
| `followup` | 2 | 2 | 2 / 2 (`100%`) | 2 / 2 | 2 / 2 | 0 | 2 |
| `absence` | 4 | 0 | 4 / 4 (`100%`) | N/A | N/A | 0 | 3 |
| **Total** | **24** | **20** | **24 / 24 (`100%`)** | **20 / 20 (`100%`)** | **20 / 20 (`100%`)** | **0 / 20 (`0%`)** | **23** |

---

## 5. Measured Latency (`uet-lite-bm25` Local Headless)

- **Retrieval (`24` turns):** `p50 = 1 ms` (`0.001s`), `p95 = 2 ms` (`0.002s`), `max = 2 ms` (`0.002s`).
- **End-to-End (`24` turns):** `p50 = 1.1385s`, `p95 = 1.6032s`, `max = 1.827s`.
- **End-to-End (`20` answered turns):** `p50 = 1.1385s`, `p95 = 1.562s`, `max = 1.827s`.
