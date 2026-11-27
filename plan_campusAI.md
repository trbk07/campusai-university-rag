# CampusAI — Kế hoạch cải thiện cốt lõi trong 10 ngày (VDT)

> **Nhân lực:** 1 developer · **Thời gian:** 4–6 giờ/ngày · **Thời lượng:** 10 ngày chính + tối đa 2 ngày dự phòng (40–60 giờ chính).
>
> **Mục tiêu:** sửa bốn trụ cột có ảnh hưởng trực tiếp đến chất lượng đầu ra: Retrieval, OCR, Grounding/Citation và Evaluation. Đây không phải kế hoạch hoàn thiện production 100%.

## Nguyên tắc và ràng buộc

1. Không viết lại kiến trúc RAG; chỉ sửa nguyên nhân có thể tái hiện.
2. Mọi bug đã sửa phải có regression test. Mọi thay đổi ranking/OCR phải có so sánh trước–sau.
3. Không thêm model/framework/dependency nếu chưa chứng minh cần thiết.
4. Không sửa PDF gốc, gold answer, nhãn hoặc threshold để tăng điểm.
5. Không ghép kết quả từ nhiều commit/candidate thành một accuracy.
6. Không commit API key, PDF riêng tư, gold answer hoặc raw logs chứa dữ liệu nhạy cảm.
7. Giữ baseline/index cũ; nếu cần re-ingest, tạo candidate snapshot riêng.
8. Mỗi ngày kết thúc bằng commit nhỏ, test report và nhật ký thay đổi.

## Trạng thái repo và quy tắc đánh giá

- BM25 được index riêng theo document; mỗi index có document frequency và average document length riêng.
- `HybridRetriever.search()` gom các BM25 result list của nhiều document rồi sort raw score trước RRF. Đây là **rủi ro cần kiểm chứng**, không mặc định là bug trước khi có fixture và benchmark.
- RapidOCR có pixel guard ở nhánh hybrid image regions; nhánh full-page cần guard trước `get_pixmap()`.
- Tesseract worker đã có pixel guard và chạy subprocess có deadline. Timeout RapidOCR trực tiếp là cooperative, không phải hard-kill timeout.
- Claim verifier kết hợp exact markers, numeric/condition checks và lexical overlap. Grounding finalizer kiểm tra evidence nhìn thấy trong citation quote. Không thay toàn bộ bằng token overlap hoặc thêm NLI model vội vàng.
- Repo đã có nhiều regression tests cho OCR, bảng, claims, citations, context và source scope. Bổ sung test theo lỗ hổng mới, tránh trùng test đã có.
- CI hiện chạy offline tests; CI PASS không tự chứng minh semantic answer accuracy hoặc OCR accuracy trên PDF thật.

`AGENTS.md` và `plan.md` khóa các câu hỏi đã gửi. Golden R15 strict gần nhất là **68/100**; Gemini Chat review **81/100** là review hồi cứu theo rubric khác, không thay thế strict score. Roadmap ghi nhận 112 câu/lượt khóa và sau đó thêm batch 112 lượt; không chạy lại Golden100, không gửi lại câu đã khóa, kể cả provider-error/interrupted.

Trước live evaluation, kiểm tra local:
- `evaluation/results/campusai_100_remediation_20261103/results.json` — `question_lock_registry`.
- Các attempt journals còn lưu trên máy.

Nếu không đọc được registry/journal hoặc không chứng minh được câu hỏi mới, **không gọi Gemini**. Dùng offline tests/replay và ghi live evaluation là BLOCKED. `blind_holdout.py` yêu cầu tối thiểu 200 case cùng review worker/isolation receipt độc lập. Bộ 20–30 câu ở kế hoạch này chỉ là **development diagnostic**, không phải blind holdout. Không giảm gate hoặc tuyên bố RAG-95 PASS trong 10 ngày.

### Nhịp làm việc mỗi ngày

| Hoạt động | Thời lượng |
|---|---:|
| Đọc code/tái hiện/chốt giả thuyết | 30–60 phút |
| Implement | 2–3 giờ |
| Test/debug | 1–1,5 giờ |
| Ghi bằng chứng/commit | 30 phút |

Lưu artifact thử nghiệm local, ví dụ `evaluation/results/vdt_10day/{baseline,retrieval,ocr,grounding,dev_evaluation,final}/`. Chỉ commit báo cáo tổng hợp đã rà soát, không commit dữ liệu riêng tư.

---

# Ngày 1 — Freeze baseline và chọn lỗi có tác động cao

**Thời lượng:** 4–6 giờ. **Mục tiêu:** xác định candidate, trạng thái test và nguyên nhân cần sửa. Không thay thuật toán trong ngày này.

## Task 1.1 — Freeze candidate (45–60 phút)

**Đọc/kiểm tra:** `AGENTS.md`, `plan.md`, `README.md`, `pyproject.toml`, `uv.lock`, `configs/`, `src/campusai/retrieval/hybrid.py`, `src/campusai/ingestion/ocr.py`, `src/campusai/rag/claims.py`, `src/campusai/rag/grounding.py`.

**Làm:**
1. Kiểm tra `git status`, branch, HEAD SHA.
2. Xác định thay đổi dở dang và không tự ý xóa.
3. Ghi Python/OS, profile, model name/revision, OCR backend.
4. Ghi SHA-256 PDF/index dùng cho thử nghiệm nếu có quyền truy cập.
5. Không đổi model, prompt, profile hoặc index trong lúc freeze.

**Đầu ra:** `baseline/commit.txt`, `baseline/environment.txt`, `baseline/source-index-hashes.json`, `baseline/known-limitations.md`.

**PASS:** có commit baseline cụ thể; biết rõ PDF/index nào thuộc candidate; không có thay đổi ngoài ý muốn.

## Task 1.2 — Chạy regression suite (60–90 phút)

```bash
uv sync --frozen --extra dev --extra feasibility --extra ocr
uv run --no-sync python -m pytest -q tests
uv run --no-sync python -m scripts.dev.secret_scan
git diff --check
```

**Làm:** lưu số PASS/FAIL/SKIP và thời gian; phân biệt lỗi môi trường với regression; không sửa test để che lỗi.

**Đầu ra:** `baseline/test-results.txt`, `baseline/secret-scan.txt`, `baseline/test-summary.md`.

**PASS:** có kết quả chạy thật, secret scan PASS; nếu baseline fail thì ghi rõ và quyết định xử lý.

## Task 1.3 — Tạo priority bug list (60–90 phút)

**Đọc:** `plan.md`, `docs/PROJECT_OVERVIEW.md`, `tests/test_ingestion_performance.py`, `tests/test_rag_remediation.py`, `tests/test_local_acceptance.py`.

Phân loại: (a) retrieval ranking khi nhiều PDF, document order, filter; (b) OCR full-page RapidOCR, symbol/table fidelity, cache policy; (c) grounding false-positive, thiếu điều kiện/ngoại lệ, citation; (d) evaluation: transport success ≠ semantic accuracy.

**Đầu ra:** `baseline/priority-bugs.md` có triệu chứng, file, test/trace tái hiện, mức ưu tiên.

**PASS:** chọn tối đa 3 lỗi code P0/P1 phù hợp 10 ngày; loại refactor, FAISS, multi-user, dashboard khỏi scope.

**Milestone D1:** baseline freeze và bug list theo nguyên nhân.

---

# Ngày 2 — Điều tra BM25 multi-document ranking

**Thời lượng:** 4–6 giờ. **Mục tiêu:** chọn cách hợp nhất ranking không so sánh raw score của các corpus khác nhau như cùng thang đo.

## Task 2.1 — Tái hiện score comparability (90 phút)

**File:** `src/campusai/retrieval/bm25_index.py`, `hybrid.py`, `fusion.py`, `index_builder.py`, `tests/test_ingestion_performance.py`.

**Điểm code:**
- `BM25Index.build()`: DF và avgdl được tính theo index hiện tại.
- `BM25Index.search()`: IDF dùng N và DF của index hiện tại.
- `HybridRetriever.search()`: nhiều BM25 list được gom rồi sort raw score trước RRF.
- Kiểm tra cả `body_ranked`, `eligible_ids`, filters, exact-code fallback, `candidate_limit`, threshold.

**Làm:** tạo synthetic fixture tối thiểu 3 document: A dài/nhiều chunk/từ lặp; B ngắn/có evidence liên quan; C trùng từ khóa nhưng sai ngữ cảnh. Đảo thứ tự `doc_ids` để kiểm tra document order bias.

**Đầu ra:** `retrieval/bm25-multidoc-reproduction.md` và fixture test.

**PASS:** test tái hiện rủi ro hoặc chứng minh nó không xuất hiện trong phạm vi đã thử; không kết luận từ một ví dụ.

## Task 2.2 — So sánh tối đa 3 phương án (2–3 giờ)

- **A — Current raw-score sort:** baseline đối chứng.
- **B — Per-document rank fusion:** giữ ranking từng index và kết hợp rank (ví dụ RRF), không so raw score khác corpus.
- **C — Global BM25:** tính statistics chung trên selected corpus; kiểm tra language/tokenizer, cache và chi phí rebuild.

So sánh thứ tự, invariance theo document order, corpus ngắn/dài, false positive, latency, candidate count, BM25-only và Hybrid RRF.

**Đầu ra:** `retrieval/bm25-strategy-comparison.md`, quyết định phương án.

**PASS:** chọn phương án theo bằng chứng. Nếu không chứng minh phương án mới tốt hơn, giữ code hiện tại và ghi rõ giới hạn; không sửa chỉ để khác.

**Milestone D2:** có thiết kế, fixture và contract cần bảo toàn.

---

# Ngày 3 — Implement Retrieval fix và regression

**Thời lượng:** 4–6 giờ. **Mục tiêu:** sửa đúng phương án D2, bảo toàn source scope.

## Task 3.1 — Implement (2–3 giờ)

**File có thể sửa:** `src/campusai/retrieval/hybrid.py`, `fusion.py`, `bm25_index.py` (chỉ khi phương án yêu cầu).

**Làm:**
1. Giữ riêng ranking list theo document trước khi hợp nhất.
2. Không trộn raw score khác corpus nếu chưa chứng minh comparability.
3. Giữ `chunk_id`, `doc_id`, provenance.
4. Bảo toàn `eligible_ids`, filters, `top_k`, candidate limit.
5. Nếu score semantics thay đổi, kiểm tra threshold/calibration policy phụ thuộc score; không dùng threshold cũ máy móc.
6. Không đổi exact-code route/linked table retrieval nếu không cần.

**Đầu ra:** patch nhỏ và `retrieval/implementation-notes.md`.

**PASS:** thứ tự không phụ thuộc `doc_ids`; không trả chunk ngoài scope; exact-code/filter/page/fallback vẫn đúng.

## Task 3.2 — Regression tests (1,5–2 giờ)

**File đề xuất:** `tests/test_retrieval_ranking.py`.

Test tối thiểu:
1. Document order không đổi BM25 ranking.
2. Không so raw local BM25 score như global score.
3. Corpus ngắn/dài cạnh tranh không thiên lệch theo thứ tự.
4. `eligible_ids`/filter giữ đúng qua nhiều document.
5. Selected scope loại chunk không được chọn.
6. Duplicate chunk ID across documents fail safely.
7. Dense index thiếu/empty vẫn có BM25 fallback hợp lệ.
8. Tie ranking deterministic.

```bash
uv run --no-sync python -m pytest -q tests/test_retrieval_ranking.py
uv run --no-sync python -m pytest -q tests/test_ingestion_performance.py -k bm25
```

**Đầu ra:** test mới, `retrieval/retrieval-regression.txt`, `retrieval/before-after-summary.md`.

**PASS:** test mới và test BM25 hiện có PASS, gồm score, duplicate terms, ties, filters; source scope không regression.

**Milestone D3:** retrieval patch có regression và before/after trên fixture.

---

# Ngày 4 — Bảo vệ RapidOCR full-page render

**Thời lượng:** 4–6 giờ. **Mục tiêu:** chặn trang quá lớn trước khi gọi `get_pixmap()`.

## Task 4.1 — Audit render paths (45–60 phút)

**File:** `src/campusai/ingestion/ocr.py`, `tesseract_worker.py`, `tesseract_process.py`, `tests/test_ingestion_performance.py`.

Nhánh `hybrid_regions` trong `ocr.py` có check `rect.get_area() * scale**2` trước render. Kiểm tra riêng full-page RapidOCR. Tesseract worker có `render_page` pixel guard. Xác nhận `OCRLimitExceeded.partial` được giữ đúng.

**Đầu ra:** `ocr/rapidocr-render-audit.md`.

**PASS:** xác định được nhánh guard thiếu và test chứng minh guard chạy trước render.

## Task 4.2 — Implement guard (1,5–2 giờ)

**File chính:** `src/campusai/ingestion/ocr.py`.

**Làm:**
1. Tạo helper/constant cho pixel cap theo policy hiện tại (20 triệu pixel nếu giữ đúng policy).
2. Tính pixel dự kiến từ page rect, rotation/clip và scale trước `get_pixmap()`.
3. Dùng helper cho full-page RapidOCR.
4. Đồng bộ logic region, tránh hai policy lệch nhau.
5. Vượt cap thì raise `OCRLimitExceeded`, giữ partial pages.
6. Không tự động tăng/giảm scale trong patch này; thay đổi resolution phải benchmark riêng.
7. Không đổi policy Tesseract/VietOCR nếu không có test/lý do.

**Đầu ra:** pixel guard trước render.

**PASS:** trang vượt cap bị chặn trước allocation; trang hợp lệ xử lý bình thường; partial page order/physical page đúng.

## Task 4.3 — Tests (1,5–2 giờ)

**File:** `tests/test_ocr_render_limits.py` hoặc `tests/test_ingestion_performance.py`.

Test: trang dưới cap render; trang vượt cap bị chặn trước `get_pixmap`; biên đúng cap; rotation 90/180/270; hybrid region cap; partial pages; page selection chỉ xử lý physical pages yêu cầu.

**Đầu ra:** test report `ocr/ocr-pixel-guard-tests.txt`.

**PASS:** guard test không cần OCR model thật; test adaptive scaling/pixel policy hiện có vẫn PASS.

**Milestone D4:** RapidOCR full-page path được bảo vệ trước allocation lớn.

---

# Ngày 5 — Kiểm chứng OCR trên PDF thật

**Thời lượng:** 4–6 giờ. **Mục tiêu:** xác minh không mất trang, sai tọa độ, hỏng bảng/ký hiệu.

## Task 5.1 — Chọn mẫu (60–90 phút)

Chọn 5–10 trang PDF có quyền sử dụng: scan chữ nhỏ; bảng nhiều cột; ký hiệu/điều kiện; sơ đồ/nhóm môn; native-text đối chứng.

Ghi PDF SHA-256, physical page, ground-truth transcription và vùng prose/table/symbol/diagram. Không commit PDF riêng tư.

**Đầu ra:** `ocr/sample-manifest.json`, `ocr/ground-truth-notes.md`.

**PASS:** mỗi trang có source hash, physical page và ground truth độc lập (không dùng output OCR làm gold).

## Task 5.2 — Đo chất lượng (2 giờ)

**Tool/file:** `scripts/release/measure_ocr.py`, `ocr.py`, `tesseract_worker.py`, `ocr_symbols.py`, `ocr_tables.py`, `table_extractor.py`.

Lưu ý `measure_ocr.py` hiện đo Tesseract page/batch timing, **không phải accuracy và không phải RapidOCR benchmark**. So sánh output backend thật của candidate với ground truth: CER/WER, table cell accuracy, row/column association, symbol correctness, physical page và bounding boxes. Báo sample size; không suy rộng thành OCR accuracy toàn corpus.

**Đầu ra:** `ocr/ocr-quality-report.md`, `ocr/ocr-before-after.json`.

**PASS:** không mất trang/đổi physical page; không regression trên mẫu; kiểm tra quan hệ hàng/cột, không chỉ string similarity; ký hiệu không chắc được giữ nguyên/đánh dấu.

## Task 5.3 — Policy/cache/re-ingestion (60–90 phút)

**File:** `jobs.py`, `pipeline.py`, `validate.py`, `documents/registry.py`, `tests/test_ingestion_performance.py`.

Nếu OCR semantics đổi, xác định policy version/cache identity có cần bump. Checkpoint cũ không được giả làm output policy mới. Reprocess trong candidate snapshot; chỉ re-ingest tài liệu bị ảnh hưởng; không rebuild vector nếu embedding/chunk semantics không đổi; registry chỉ publish snapshot commit thành công.

**Đầu ra:** `ocr/reingestion-checklist.md`, candidate index hashes.

**PASS:** không reuse checkpoint sai policy; ingest fail không mất dữ liệu; rollback được baseline index.

**Milestone D5:** OCR guard + sample QA có phạm vi rõ.

---

# Ngày 6 — Audit claim verifier và tạo regression cases

**Thời lượng:** 4–6 giờ. **Mục tiêu:** tìm đúng generic false acceptance/false rejection, không rewrite verifier.

## Task 6.1 — Trace claim flow (90 phút)

**File:** `src/campusai/rag/claims.py`, `grounding.py`, `citation_handles.py`, `abstention.py`, `tests/test_rag_remediation.py`, `tests/test_local_acceptance.py`.

Đọc các function: `extract_claims()`, `_exact_markers()`, `_markers_match()`, `align_claims()`, `_grounding_finalize()`, `validate_quote()`, `validate_citation()`.

Trace raw model payload → claim extraction → citation map → visible evidence quote → alignment → final answer. Kiểm tra claim splitting, foreign citation IDs, metadata/source name tạo overlap, số/điều kiện/ngoại lệ và multi-evidence.

**Đầu ra:** `grounding/claim-verifier-audit.md` + data-flow diagram.

**PASS:** giải thích được vì sao claim supported/rejected; phân biệt retrieval miss, evidence visibility, alignment và citation failure.

## Task 6.2 — Synthetic claim-evidence cases (2–3 giờ)

Tạo 15–20 cặp synthetic:
- paraphrase đúng nghĩa nhưng khác chữ;
- sai số liệu, nhiều từ giống;
- đúng số nhưng sai đối tượng/course;
- đảo min/max/exact;
- đảo phủ định/ngoại lệ;
- claim source A nhưng citation B;
- evidence chia 2 chunks;
- table row trùng số nhưng sai course/header;
- quote không chứa proof;
- answer có claim supported + unsupported.

**File:** `tests/test_grounding_core.py` và fixture tổng hợp.

**Đầu ra:** `grounding/claim-case-matrix.md`.

**PASS:** mỗi test có expected status/reason; có positive và negative cases; không dùng model output làm gold.

**Milestone D6:** xác định generic fallback nào cần sửa và hard checks nào phải giữ.

---

# Ngày 7 — Sửa Grounding/Citation có giới hạn

**Thời lượng:** 4–6 giờ. **Mục tiêu:** sửa false acceptance/false rejection tái hiện được.

## Task 7.1 — Sửa generic alignment (2–3 giờ)

**File:** `claims.py`; kiểm soát bằng `grounding.py`, `citation_handles.py`, `abstention.py`.

**Làm:**
1. Ưu tiên generic fallback trong `align_claims()`, không rewrite toàn function.
2. Source name/heading/metadata overlap không tự chứng minh fact nếu visible quote không chứa quan hệ cần thiết.
3. Giữ exact markers cho code, số, ngày, polarity, min/max/exact.
4. Giữ specialized verifier cho table row, course code, credit, grade range, calculation.
5. Không cho chunk document khác chứng minh claim thuộc source đã chọn.
6. Không đổi multi-evidence logic nếu không có test.
7. Mặc định **không thêm NLI model trong 10 ngày**. Chỉ cân nhắc nếu false acceptance không giải quyết được bằng rule/typed evidence và đã đo precision/recall.

**Đầu ra:** patch nhỏ và `grounding/change-rationale.md`.

**PASS:** false-positive regression được chặn; paraphrase hợp lệ vẫn supported; không tạo false abstention hàng loạt.

## Task 7.2 — Citation/abstention contract (1,5–2 giờ)

Test: citation thuộc request hiện tại; handle ngoài request reject; quote nằm trong source; physical page thuộc page range; unsupported/contradicted claim không public như fact; abstention reason phân biệt no evidence/conflict/unsupported/invalid citation; câu có đủ evidence không false-abstain.

**Đầu ra:** mở rộng `tests/test_grounding_core.py`, `grounding/citation-abstention-tests.txt`.

**PASS:** không citation giả/ngoài request trong test; không unsupported claim public; test remediation/local acceptance hiện có PASS.

**Milestone D7:** grounding được siết tại đúng điểm yếu, không phá proof rules.

---

# Ngày 8 — Evaluation có kiểm soát

**Thời lượng:** 4–6 giờ. **Mục tiêu:** có bằng chứng trước/sau mà không vi phạm question lock.

## Task 8.1 — Kiểm registry trước live evaluation (45–60 phút)

**File local:** `evaluation/results/campusai_100_remediation_20261103/results.json` và retained attempt journals.

Đọc `question_lock_registry`; tính cả PASS/FAIL/provider-error/interrupted. Đối chiếu hash từng câu dự định dùng. Không tạo biến thể bề mặt của câu khóa rồi gọi là câu mới. Nếu registry/journal thiếu hoặc không đọc được, dừng live evaluation.

**Đầu ra:** `dev_evaluation/question-lock-check.md`.

**PASS:** có bằng chứng câu mới chưa xuất hiện; nếu không, live run BLOCKED.

## Task 8.2 — Offline review output cũ (45–60 phút)

Dùng QA-95-RUN 08/11 hoặc artifact local chỉ khi hash/source candidate/protocol xác minh được. Ghi rõ candidate; không gán output cũ cho code mới; không cộng điểm 68/100, 81/100 hay các batch. Nếu artifact thiếu/hash không kiểm được, ghi unavailable.

**Đầu ra:** `dev_evaluation/offline-error-review.md`.

**PASS:** mỗi lỗi gắn candidate identity; không tạo accuracy mới từ output cũ/AI retrospective review.

## Task 8.3 — Dev diagnostic 20–30 câu mới (2–3 giờ, chỉ khi lock check PASS)

Phân bổ gợi ý: direct lookup 4–5; numbers/tables/symbols 4–5; conditions/exceptions 4–5; multi-document/source ownership 4–5; insufficient evidence/abstention 4–5.

Gold/evidence/page được giữ riêng, không đưa vào inference. Freeze một candidate, profile, PDF/index, prompt. Lưu raw output, citation, trace, provider status, hashes. Nếu provider 503 liên tiếp, dừng theo policy; không reset quota/retry collector. `verify_answers.py` hiện chọn tất cả ready documents trong local library; chỉ dùng nếu library đúng scope, nếu không thì không dùng cho case cần scope hẹp. Structural/transport checks không phải semantic review.

**Đầu ra:** `dev_evaluation/new-dev-cases.csv`, `predictions.json`, `dev-diagnostic-report.md`.

**PASS:** ghi đủ attempted/success/provider failure/blocked/missing; rubric gồm required facts, source scope, citation quote/page, hallucination, abstention. Gọi rõ là dev diagnostic, không phải blind hoặc accuracy chứng nhận.

**Milestone D8:** diagnostic report audit được; không gửi lại câu khóa.

---

# Ngày 9 — Sửa tối đa 1–3 lỗi còn lại và freeze candidate

**Thời lượng:** 4–6 giờ.

## Task 9.1 — Chọn lỗi (45 phút)

**Nguồn:** retrieval before/after, OCR report, grounding case matrix, dev diagnostic report, `plan.md`.

Ưu tiên: sai source/trường/ngành/học kỳ; sai số/điều kiện/ngoại lệ/quan hệ bảng; citation không proof; hallucination; false abstention; latency chỉ khi cản demo.

**Đầu ra:** `final/remaining-bugs.md`, tối đa 3 bug có test/trace.

## Task 9.2 — Implement và regression (2–3 giờ)

Viết test tái hiện trước; sửa nguyên nhân tổng quát; chạy targeted + cross-layer tests. Chỉ sửa module đã xác định; không thay nhiều tầng cùng lúc. Nếu regression nhóm khác, rollback hoặc sửa trước khi tiếp tục.

**Đầu ra:** patch, test report, `final/fix-log.md`.

**PASS:** test tái hiện nay PASS; không có regression P0/P1; không dùng benchmark case ID/question-specific lookup trong runtime.

## Task 9.3 — Freeze (30–45 phút)

Ghi HEAD SHA, config/model/index identity. Không đổi prompt/model sau khi bắt đầu final acceptance.

**Đầu ra:** `final/candidate-freeze.txt`.

**Milestone D9:** một candidate duy nhất, có thể nghiệm thu.

---

# Ngày 10 — Final acceptance, demo và VDT report

**Thời lượng:** 4–6 giờ.

## Task 10.1 — Full regression và security (60–90 phút)

```bash
uv run --no-sync python -m pytest -q tests
uv run --no-sync python -m scripts.dev.secret_scan
git diff --check
```

Chạy targeted retrieval/OCR/grounding tests riêng; kiểm tra git status/diff; kiểm tra GitHub Actions sau push.

**Đầu ra:** `final/full-test-results.txt`, `secret-scan.txt`, `ci-link.txt`, `final-commit.txt`.

**PASS:** full suite PASS; không có SKIP không giải thích; secret scan PASS; CI PASS; diff không chứa dữ liệu/secret ngoài ý muốn.

## Task 10.2 — E2E demo (60–90 phút)

Kịch bản 3–4 phút:
1. Mở app với bộ PDF đã chuẩn bị.
2. Tra cứu fact có citation.
3. Tra cứu giá trị trong bảng hoặc trang scan.
4. Hỏi điều kiện/ngoại lệ.
5. So sánh hai tài liệu nếu có nguồn.
6. Hỏi câu thiếu evidence để minh họa abstention.
7. Mở citation kiểm tra đúng trang/đoạn.

Không dùng answer viết tay thay output thật. Nếu provider unavailable, dùng recorded trace có hash và ghi rõ recorded, không giả live. Chỉ demo PDF có quyền sử dụng.

**Đầu ra:** `final/demo-script.md`, recording/screenshots nếu cần.

**PASS:** demo end-to-end ổn định; citation đúng nguồn/trang; có abstention example.

## Task 10.3 — Technical report (60–90 phút)

Cập nhật `plan_campusAI.md`; cập nhật `plan.md` chỉ khi có evidence thật; cập nhật `docs/PROJECT_OVERVIEW.md` nếu trạng thái/kiến trúc đổi.

Report gồm: baseline/candidate SHA; vấn đề gốc; file code thay đổi; test trước/sau; retrieval ablation; OCR sample size + CER/WER/table checks; claim/citation results; dev diagnostic + provider failures/missing; giới hạn; backlog.

**PASS:** không tuyên bố 95% khi protocol không hỗ trợ; giữ R15 68/100 là historical baseline; tách code correctness, structural correctness và semantic answer quality; mọi số có log/hash.

**Milestone D10:** candidate freeze, regression PASS, bằng chứng trong phạm vi đo, demo và report trung thực.

---

# Milestone và Definition of Done

| Milestone | Deadline | Đầu ra | Điều kiện |
|---|---|---|---|
| M0 Baseline | D1 | Commit/env/test baseline | Biết candidate và trạng thái test |
| M1 Retrieval | D2–D3 | Comparison + patch + tests | Ranking deterministic, scope đúng |
| M2 OCR | D4–D5 | Pixel guard + sample report | Chặn trước render, không mất trang |
| M3 Grounding | D6–D7 | Audit + regression + patch | Claim/citation/abstention được test |
| M4 Evaluation | D8 | Lock check + offline + dev diagnostic | Không gửi câu khóa, không gọi blind |
| M5 Freeze | D9 | Candidate SHA + fix log | Một candidate duy nhất |
| M6 Acceptance | D10 | Full tests + demo + report | Có bằng chứng và giới hạn rõ |

## Retrieval
- [ ] Kiểm tra raw BM25 score giữa các document index.
- [ ] So sánh current strategy với rank-based/global strategy.
- [ ] Ranking không phụ thuộc thứ tự doc_ids.
- [ ] Source scope/filter đúng.
- [ ] Regression PASS.

## OCR
- [ ] RapidOCR full-page pixel guard trước `get_pixmap()`.
- [ ] Region/Tesseract guard không regression.
- [ ] Cooperative timeout được mô tả chính xác, không gọi hard timeout.
- [ ] Physical page/order/partial/provenance đúng.
- [ ] Có kiểm tra 5–10 trang thật hoặc ghi lý do chưa thể.
- [ ] Không suy rộng CER/WER từ mẫu nhỏ.

## Grounding/Citation
- [ ] Regression cho số, phủ định, điều kiện, ngoại lệ, source ownership.
- [ ] Generic overlap không tự chứng minh claim nếu visible evidence không có quan hệ cần thiết.
- [ ] Citation handle thuộc request.
- [ ] Quote và physical page được kiểm tra.
- [ ] Unsupported/contradicted không public như fact.
- [ ] Không thêm NLI nếu chưa có bằng chứng cần thiết.

## Evaluation
- [ ] Kiểm `question_lock_registry` và journals.
- [ ] Không gửi lại 224 câu hỏi/lượt đã khóa.
- [ ] Không ghép candidate.
- [ ] Tách provider failure khỏi semantic quality.
- [ ] Dev diagnostic không gọi là blind.
- [ ] Không tuyên bố RAG-95/blind PASS khi chưa đạt protocol 200 case + independent review.

## Final
- [ ] Full tests PASS.
- [ ] Secret scan PASS.
- [ ] Diff sạch, không PDF/gold/secret ngoài ý muốn.
- [ ] Candidate SHA được ghi.
- [ ] Demo E2E chạy.
- [ ] Báo cáo kết quả và giới hạn.

---

# Dự phòng D11–D12

| Ngày | Dùng cho | Không dùng cho |
|---|---|---|
| D11 | Fix regression P0/P1, re-run tests, kiểm tra re-ingestion/index | Feature mới hoặc refactor lớn |
| D12 | Hoàn tất demo, đối chiếu report, kiểm hash/artifact | Gửi lại câu khóa hoặc tuning theo blind holdout |

Nếu không cần dự phòng, dùng để luyện giải thích kiến trúc và trade-off khi mentor hỏi.

# Backlog sau VDT

Chủ động hoãn:
- NLI/cross-encoder verifier mới nếu chưa có false acceptance được chứng minh.
- Bật reranker mặc định/đổi retrieval model.
- FAISS/HNSW/vector DB.
- Refactor toàn bộ `grounding.py`, `service.py`, `hybrid.py`, `web_documents.py`.
- Multi-user/authentication/production deployment.
- Upload streaming toàn diện.
- Confidence calibration nâng cao.
- Dashboard/analytics/Knowledge Graph.
- Blind holdout 200 case nếu chưa có reviewer worker và isolation receipt đúng protocol.

## Kết luận

Trong 10 ngày, tập trung vào: **(1) retrieval chọn đúng evidence, (2) OCR đọc và giới hạn tài nguyên an toàn, (3) grounding chứng minh claim từ đúng evidence/citation, (4) evaluation có kiểm soát và không làm sai số liệu.**

Mục tiêu không phải CampusAI hoàn thiện 100%. Mục tiêu là một candidate gọn, ổn định, có bằng chứng kỹ thuật đủ tốt để demo và bảo vệ tại VDT; phần còn lại giữ thành backlog sau đó.
