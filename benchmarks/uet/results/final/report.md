# CampusAI UET Admissions — Final `held-out40` (`T7`) Evaluation Report

**Verdict:** **`NOT_MET`** (`4 / 6` Acceptance Gates passed; `T8` public launch **NOT OPENED**; Render staging remains locked with `CAMPUSAI_STAGING_TOKEN`).

**Candidate Frozen at Tag `uet-pre-heldout`:**
- Base Git SHA: `133c4387b00265179048be194a6404e78f58e822` (manifest freeze commit `db720fb0`, tag `uet-pre-heldout`)
- Retrieval Profile: `uet-lite-bm25` (`uet-release-reviewed-source-candidate-20261129`, corpus SHA-256 `f6a4aa2deb00b8946d5e5ab4058dc75c40c8dff5cada1bbc9e6b58566012b87d`)
- Model / Mode: `gemini-3.5-flash-lite` (`configs/free_llm.yaml`, `natural_grounded`, `max_retries: 0`)
- Frozen Manifest: [frozen_manifest.json](frozen_manifest.json) · Scores JSON: [scores.json](scores.json)

---

## 1. Execution & Protocol Integrity

- All `40` turns (`35` answerable, `5` absence) in `holdout.questions.jsonl` were executed **exactly once** in isolated `HeadlessLocal` Chrome with zero question retries, zero held-out tuning, and zero edits between segments.
- Collection ran sequentially in segments `seg1` (turns 1–10), `seg2` (turns 11–17; interrupted during post-turn wait after turn 17 by an environment server restart with locks persisted), `seg2b` (turns 18–20, all `reset=true`), `seg3` (turns 21–30), and `seg4` (turns 31–40). No completed turn was ever re-sent.
- **Total questions:** `40` · **Total provider calls:** `41` (`<= 80` cap) · **Provider transport errors:** `0` · **HTTP `502 answer_validation_failed`:** `4` (kept in E2E denominator).

---

## 2. Six Acceptance Gates (`T7.3`)

| Gate | Requirement | Measured (`n/N`) | Rate | Status |
| :--- | :--- | :--- | :--- | :--- |
| 1. End-to-End Answer Accuracy | `>= 90%` (`>= 36/40`) | **`34 / 40`** | `85.00%` | **`NOT_MET`** |
| 2. Strict Evidence Recall@5 (answerable) | `>= 90%` | **`33 / 35`** | `94.29%` | **`PASS`** |
| 3. Citation Semantic Precision | `>= 95%` AND `0` hard errors | **`40 / 40` (`0` hard errors)** | `100.00%` | **`PASS`** |
| 4. Complete Cited-Answer Coverage (answerable) | `>= 90%` | **`31 / 35`** | `88.57%` | **`NOT_MET`** |
| 5. False Rejection Rate (answerable) | `<= 10%` | **`1 / 35`** *(+2 HTTP 502)* | `2.86%` | **`PASS`** |
| 6. Critical Misinformation | `== 0` | **`0 / 40`** | `0` | **`PASS`** |

---

## 3. Seven-Group Breakdown

| Question Group | Turns | Answerable | E2E Passed | Recall@5 | Cited Coverage | Validation `502` | False Rejection | Provider Calls |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `programmes` | 7 | 7 | 7 / 7 (`100.0%`) | 7 / 7 | 7 / 7 | 0 | 0 | 7 |
| `methods` | 8 | 8 | 6 / 8 (`75.0%`) | 8 / 8 | 6 / 8 | 1 | 0 | 10 |
| `scores` | 7 | 7 | 6 / 7 (`85.7%`) | 6 / 7 | 6 / 7 | 0 | 1 | 6 |
| `tuition_scholarships` | 5 | 5 | 5 / 5 (`100.0%`) | 5 / 5 | 5 / 5 | 0 | 0 | 5 |
| `procedures` | 5 | 5 | 4 / 5 (`80.0%`) | 4 / 5 | 4 / 5 | 1 | 0 | 6 |
| `followup` | 3 | 3 | 3 / 3 (`100.0%`) | 3 / 3 | 3 / 3 | 0 | 0 | 3 |
| `absence` | 5 | 0 | 3 / 5 (`60.0%`) | N/A | N/A | 2 | 0 | 4 |
| **Total** | **40** | **35** | **34 / 40 (`85.00%`)** | **33 / 35 (`94.29%`)** | **31 / 35 (`88.57%`)** | **4** | **1 / 35 (`2.86%`)** | **41** |

---

## 4. Measured Latency (`uet-lite-bm25` Local Headless)

- **Retrieval (`40` turns):** `p50 = 0.001s` (`1 ms`), `p95 = 0.002s` (`2 ms`), `max = 0.003s` (`3 ms`).
- **Server End-to-End (`40` turns):** `p50 = 1.232s`, `p95 = 5.233s`, `max = 5.749s`.
- **Server End-to-End (`32` answered turns):** `p50 = 1.232s`, `p95 = 2.330s`, `max = 5.640s`.

---

## 5. Error Analysis (No Held-Out Tuning Performed)

All six non-passing turns trace cleanly to three bounded pipeline behaviors:

1. **Validator rejection on `insufficient_evidence` responses (`3` HTTP 502 turns: `T32 uet-a-h-school-code`, `T36 uet-n-dorm-fees`, `T37 uet-n-parttime`):**
   - When evidence did not answer the query (`T36` dorm fees, `T37` part-time admissions, and `T32` where BM25 missed `"Mã cơ sở đào tạo: QHI"` vs query phrasing `"Mã trường"`), the model correctly output `status: "insufficient_evidence"` in both initial and repair attempts (`2` calls each), but `uet_grounded` rejected the abstention prose (e.g., citing `"năm 2026"` / `missing_scope_note` validation) and surfaced `HTTP 502 answer_validation_failed` instead of `200 insufficient_evidence`.
2. **Validator rejection on `uet-m-h-source-pool` (`T12`, `HTTP 502`, 2 calls):**
   - BM25 retrieved and packed the exact `2.1. Nguồn tuyển` record (`Recall@5 = True`), and the LLM produced a complete Vietnamese answer with `[E1]` markers in both attempts, but strict validator surface matching rejected the draft.
3. **Clarification false rejection on legacy programme code `CN5` (`T17 uet-c-2021-cn5`, `200 clarification`, `0` provider calls):**
   - Asking for `"điểm chuẩn THPT CN5 năm 2021"` triggered `"Bạn muốn tra điểm chuẩn của ngành nào?"` before retrieval because `CN5` (Công nghệ kỹ thuật xây dựng) does not appear in the 2026 active anchor set.
4. **Incomplete qualification omission on `uet-m-h-province-second` (`T10`, `200 answered`, partial):**
   - Delivered `1,0 điểm`, `tốt nghiệp THPT năm 2026`, `<= 3 năm`, and `cả 3 năm THPT mức tốt/giỏi` with exact page 9–10 citation, but summarized `"các ngành đào tạo phù hợp"` without listing the subject-to-programme rule (`Toán/Tin/Lý/Hóa`: all programmes; `Sinh học`: only Công nghệ nông nghiệp / Công nghệ sinh học).

---

## 6. Local Video Evidence & Public Release Hold

- Five Git-ignored `held-out40` browser session MP4s are retained locally under `.local_artifacts/uet-holdout40-20261130-seg{1,2,2b,3,4}/videos/web-session.mp4` (hashes and frame counts recorded in [scores.json](scores.json)), alongside all 6 retained `Readiness R` MP4s pending explicit owner review.
- Per Master Plan v3.3 Hard Exit Gate `T7`, because Gate 1 (`34/40 < 36/40`) and Gate 4 (`31/35 < 90%`) are **`NOT_MET`**, **`T8` Public Launch is NOT OPENED** and Render staging stays access-restricted (`CAMPUSAI_STAGING_TOKEN` active, returning `401` without staging token).
