# CampusAI Continuous Improvement Journal & Backlog (2026-12-05 / 2026-12-06)

## 1. Baseline vs. Current Metrics

| Metric | Baseline (2026-12-05) | Current (2026-12-06) | Evidence |
| :--- | :--- | :--- | :--- |
| Offline test suite | `3,847 passed, 1 skipped` | **`3,849 passed, 1 skipped`** | `pytest -q tests` (`NO_PROXY=127.0.0.1,localhost`) |
| Corpus records (official/provisional) | `242` (`uet-release-reviewed-source-candidate-20261129`, frozen preserved) | **`255`** (`uet-expanded-official-20261205`: `242` frozen + `13` verified new) | `configs/uet_expanded_bm25.yaml`, `data/uet/source_registry_20261205.json` |
| Expanded 12-query Recall@5 benchmark | `2 / 12` (`16.7%`) | **`12 / 12` (`100.0%`)** | `tests/unit/test_expanded_corpus_coverage.py` |
| Source provenance & UI host allowlist | `100%` on 242 records | **`100%`** on all `255` records (`handbook.uet.vnu.edu.vn`, `css.vnu.edu.vn`, `2489013871.e.cdneverest.net` allowlisted) | `tests/unit/test_expanded_corpus_coverage.py` |
| Degraded E2E on new policy/student topics | `429` crash on tuition-waiver / credit-system queries under rate limit | **`5 / 5` (`100%`)** answered with verified citations | `tests/unit/test_expanded_corpus_coverage.py` |
| Browser console `/favicon.ico` 404 | `1` console error per load | **`0`** (inline SVG favicon in `admissions.html`) | `src/campusai/ui/pages/admissions.html` |

## 2. Verified New Sources Added (`data/uet/expanded_records_20261205.jsonl`)

1. **Học bổng KKHT UET 2026 (`1931/QĐ-ĐHCN`, 07/8/2026)** — `https://2489013871.e.cdneverest.net/uet.edu.vn/2026/08/Quy-dinh-Hoc-bong-KKHT-UET-2026.pdf` (2 records: eligibility, 3 tiers Khá/Giỏi/Xuất sắc, >=8% tuition budget, 10 months/year, >=15 credits, tie-break rules).
2. **Sổ tay Sinh viên UET 2026 (`handbook.uet.vnu.edu.vn`)** — `hoc-bong`, `hoc-phi`, `hoc-tap`, `sinh-vien`, `lien-he`, `regulations` (9 records: ~30 non-budget/enterprise scholarships, Điểm rèn luyện 100-point rubric, Hệ Chuẩn vs CLC TT23 vs ĐMKTKT tuition billing, 100%/70%/50% tuition waivers, social allowance, CTSV Hòa Lạc contact, Library C1T, English output standard, internships/jobs `vieclam.uet.vnu.edu.vn`, student exchange, Quy chế 3626/QĐ-ĐHQGHN transfer & double-major rules).
3. **Trung tâm Hỗ trợ Sinh viên ĐHQGHN (`css.vnu.edu.vn`)** — `gioi-thieu-ve-ktx-hoa-lac-khu-bc/`, `trung-tam-ho-tro-sinh-vien-tiep-tuc-trien-khai-dang-ky-noi-tru-truc-tuyen/` (2 records: 4 VNU dormitories — Hòa Lạc Khu B,C / KTX số 4, Mỹ Đình, Mễ Trì, Ngoại ngữ — online registration `dangkynoitru.css.vnu.edu.vn`, CSS hotline & email).

## 3. Root-Cause Fixes Implemented

- **`src/campusai/rag/uet_evidence.py`**: Preserved BM25 relevance order ahead of corpus-order backfill in `broad_tuition` (fixing 2/12 misses where tuition-waiver and tuition-system records were buried behind 21 per-programme rows); added `dormitory` and `student_life` topic detection.
- **`src/campusai/rag/uet_answer.py`**: Updated `dataset_scope_note` and degraded `fb_pool` so verified official expanded records (`publication_status == "verified_official_source"`) are served cleanly instead of raising `LLMRateLimitError` (429) on qualitative/policy queries; guarded `llm is None` under `allow_provider_fallback=True`; allowlisted `handbook.uet.vnu.edu.vn` and `css.vnu.edu.vn`.
- **`src/campusai/ui/scripts/admissions.js` & `admissions.html`**: Allowlisted `handbook.uet.vnu.edu.vn`, `css.vnu.edu.vn`, and `2489013871.e.cdneverest.net` in `ALLOWED_UET_HOSTS`; added inline SVG favicon to eliminate `/favicon.ico` 404 console errors while preserving the exact 3-file static build manifest.
- **`scripts/operations/build_uet_expanded_index.py`**: Reproducible builder preserving all 242 frozen records byte-for-byte while appending deduplicated verified records and generating `configs/uet_expanded_bm25.yaml` + `data/uet/source_registry_20261205.json`.

## 4. Remaining Backlog & Blockers

- **Production index cutover (requires explicit owner deploy approval):** `Dockerfile.lite` and Render Free currently remain pinned to frozen `reviewed-index-20261129.zip` (`242` records). Promoting `index-expanded-20261205` to production requires packaging an archive, updating `Dockerfile.lite`, and owner authorization to deploy.
- **Per-major detailed course syllabi (CN1–CN21):** `Quy-chế-ĐTĐH-3626.pdf` is a scanned PDF (OCR required for full article-by-article extraction), and per-major syllabus spreadsheets on UET SharePoint require authenticated/interactive export.
- **Codex quota:** Codex CLI exhausted quota mid-session; remaining loops were executed directly by Lead.
