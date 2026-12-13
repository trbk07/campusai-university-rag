# CampusAI — UET Admissions Assistant | Master Plan v3.3
## Free-Tier Web Launch & Verified Quality Recovery Edition (Final Lock)

> **Phạm vi:** Trợ lý tư vấn tuyển sinh đại học chính quy Trường Đại học Công nghệ, ĐHQGHN (VNU-UET). 1 developer, public read-only web chatbot chạy **100% trên hạ tầng miễn phí (\$0)**, tiếng Việt là chính; không phải hệ thống SaaS đa người dùng hoặc hỏi đáp PDF tổng quát.
> **Kế hoạch thực thi duy nhất:** Bản v3.3 là phiên bản khóa cuối cho pha **Final Quality Recovery & Public Release** (trần nỗ lực 20 giờ do owner phê duyệt ngày 29/11/2026). **Hoàn thành đầy đủ các checkbox và Exit Gates từ `T1`, hai luồng song song (`T2-T6` và `H1-H3`), đến `T7-T8` đồng nghĩa sản phẩm hoàn chỉnh đã hoạt động công khai trên Internet.**
> **Hợp đồng kế thừa bắt buộc (P0.4):** Toàn bộ hợp đồng kỹ thuật v3.0 (UI design system, token màu/responsive, mockup đối chiếu, bảng security contract, quy tắc lock) được lưu bất biến tại `docs/UET_CONTRACT_v3_0.md` (tạo ở `T1`). Tất cả điều khoản trong `docs/UET_CONTRACT_v3_0.md`, `AGENTS.md` và toàn bộ quy tắc **`R01-R15`** tiếp tục có hiệu lực bắt buộc xuyên suốt pha Recovery. Không tuyên bố Universal RAG-95 cũ đã PASS.
> **Bất biến lịch sử:** Giữ nguyên toàn bộ commits, 125 journals (`1,422` câu hỏi đã khóa), snapshot nguồn, bank `80/40` gốc, tập `held-out40` (chưa mở) và toàn bộ báo cáo lịch sử.

---

## 0. Hiện trạng đã xác minh (29/11/2026) & Hạch toán ngân sách Recovery

Chi tiết 50+ hạng mục hoàn thành ở D1-D9 được lưu tách tại `docs/UET_EXECUTION_LOG.md` (tạo ở `T1`). Báo cáo hiện tại: [UET_FINAL_REPORT.md](docs/UET_FINAL_REPORT.md) · Handoff: [UET_CHECKPOINT.md](docs/UET_CHECKPOINT.md).

### 0.1. Hiện trạng kỹ thuật

| Trụ cột | Hiện trạng đã xác minh | Quyết định xử lý ở v3.3 |
| :--- | :--- | :--- |
| **Corpus & Provenance** | 242 bản ghi đã kiểm duyệt (bảng HTML gộp ô, trích đoạn trang vật lý, ngày công bố, supersession) | Audit độ phủ P0 ở `T1`; nếu bổ sung nguồn chính thức thiết yếu, **bắt buộc adjudicate** mọi cặp `(query, new_record)` xuất hiện trong ranking |
| **Retrieval & Packing** | Chấm hợp nhất `1,390` common qrels: BM25 thô `62/70` ($88.57\%$), Dense `61/70`, Hybrid `63/70`; sau explicit scoping đạt Recall@5 `66/70` ($94.29\%$), packing `68/70` ($97.14\%$) | Chốt **1 Deployment Profile duy nhất** (Track A Hybrid hoặc Track B Lite BM25) ở `T1`; chạy Readiness R và `held-out40` trên đúng 100% profile đó |
| **Generation & Validation** | Baseline `11/20`, stopped-dev `20/28`, qualification `2/7` (nguyên nhân tổng hợp: false abstention, thiếu điều kiện, response policy, hợp đồng literal-quote quá cứng) | Kiểm chứng giả thuyết `Natural Grounded Generation` + `Critical Guard` nâng cấp ở `T3-T6` trong đúng trần 3 nhóm (`G1/G2/G3`) và 2 cấu hình generation |
| **Engineering, UI & QA** | `3,558` tests offline PASS, 6 CI jobs PASS, `47/47` Chrome checks PASS, Waitress + ingress/rate-limit + static Vercel build hoàn tất | Audit active UET call graph trước khi sửa `service.py`; bổ sung `QuotaStore` bền vững cho free host và staging security có hạn chế truy cập thực sự |
| **Hosting Miễn phí (\$0)** | Container Linux BGE-M3 ngốn `2.20 GB` RSS (`11.93s` startup, `60s` dense đầu tiên) -> `BLOCKED_HOSTING`; ngoài ra Render Free / Koyeb Free không có persistent disk cho SQLite | Tách **Luồng Hosting (`H1-H3`) chạy song song** để không block code AI; dùng external free KV `QuotaStore` bảo toàn quota khi server sleep/restart |

### 0.2. Hạch toán trần 20 giờ & Trần cuộc gọi LLM (Effort Cap, không phải cam kết deadline)

| Hạng mục | Giờ dự kiến | Ghi chú kế toán |
| :--- | ---: | :--- |
| Đã tiêu thụ (`R0-R3` + chuẩn bị code `G1`) | `~4.0h` | Xác nhận giờ thực tế từ `benchmarks/uet/recovery/ledger.json` tại `T1` |
| **T1** — Lưu bất biến hợp đồng v3.0, dọn plan, chốt Profile & Audit P0 | `1.0h` | Khóa cấu trúc trước khi tách 2 luồng |
| **Luồng AI (`T2-T6`)** — Đo container local, G2, G3, Replay 5 nhóm, Native 60 lượt | `9.5h` | Chạy ngay trên máy local, **không chờ tài khoản hosting** |
| **Luồng Hosting (`H1-H3`)** — Xác minh \$0 host, `QuotaStore` bền vững, Staging security | `2.0h` | Chạy song song; bắt buộc hoàn tất trước cổng hội tụ `T7` |
| **T7** — Đóng băng đầy đủ & Chạy `held-out40` đúng 1 lần | `1.5h` | Chỉ mở khi `T6` PASS **VÀ** `H1-H3` xác minh khả thi cho đúng profile |
| **T8** — Public Deploy (0 đổi hành vi AI), External Smoke & Release `v1.0.0` | `1.0h` | Chỉ công bố URL sau khi staging security và smoke PASS |
| **Buffer dự phòng** | `1.0h` | Dành cho review nguồn, xử lý lỗi provider hoặc sửa 1 bug generic |
| **Tổng trần Recovery** | **`20.0h`** | Không tự gia hạn khi hết trần mà chưa có phê duyệt của owner |

**Hạch toán song song câu hỏi và cuộc gọi provider (Repair Accounting):**
* Giới hạn Free Tier hiện có của owner: `15 RPM`, `250,000 input TPM`, `500 RPD` (`Billing not set up`).
* Với chính sách tối đa **1 lượt repair trong cùng 1 request** (cùng durable quota/circuit guard):
  * **Pha phát triển (`T6`):** tối đa **`60` lượt câu hỏi (`total_questions`)** -> tương ứng trần tối đa **`120` cuộc gọi provider (`total_provider_calls`)**.
  * **Pha nghiệm thu (`T7` — `held-out40`):** **`40` lượt câu hỏi (`total_questions`)** -> tương ứng trần tối đa **`80` cuộc gọi provider (`total_provider_calls`)**.
* Mọi log và báo cáo bắt buộc tách riêng 2 cột `total_questions` và `total_provider_calls`; cả hai đều trừ trực tiếp vào quota thật.

---

## 1. Chiến lược Hạ tầng Web Miễn phí 100% (\$0) & Kiến trúc 2 Luồng Song Song

**3 nguyên tắc bất di bất dịch:**
1. **Chi phí bằng \$0 tuyệt đối:** Không nâng cấp tài khoản trả phí, không dùng paid fallback, không chạy tunnel từ máy cá nhân hay Colab/Kaggle làm server public.
2. **Không để Hosting khóa chết luồng AI (`P0.3`):** Ngay sau khi owner chọn Deployment Profile tại `T1`, luồng **AI (`T2-T6`)** và luồng **Hosting (`H1-H3`)** chạy song song độc lập. Tuy nhiên, **cấm mở `held-out40` (`T7`)** nếu phương án hosting khả thi cho đúng profile chưa được xác minh.
3. **Nghiệm thu đúng cái sẽ đưa lên web (Deploy-What-You-Test):** Tuyệt đối không chạy `held-out40` bằng Hybrid BGE-M3 rồi mới đổi sang BM25 khi deploy. Nếu đổi profile sau khi đã mở `held-out40`, cấm tái sử dụng `held-out40` cho profile mới.

```text
T1: Bảo toàn hợp đồng v3.0 + Khóa Ledger + Owner chốt 1 Deployment Profile (Track B Lite hoặc Track A)
        │
        ├───────────────────────────────────────┬───────────────────────────────────────┐
        ▼                                       ▼                                       │
[LUỒNG AI — CHẠY NGAY KHÔNG CHỜ HOSTING]  [LUỒNG HOSTING $0 — CHẠY SONG SONG]          │
  T2: Build & đo Docker local + 80-dev      H1: Xác minh tài khoản & giới hạn free     │
      Recall@5 >= 90%                           (Render/Koyeb/OCI + Vercel/CF Pages)   │
  T3: Code G2 (Context & Clarification)     H2: External free QuotaStore (HTTP KV)     │
  T4: Code G3 + Critical Guard nâng cấp         & Test bền vững qua restart/sleep      │
  T5: Offline Replay 5 nhóm (0 LLM)         H3: Staging có khóa truy cập thực sự,      │
  T6: Remaining 36 native (12 diagnostics + 24 Readiness R)           đo cold start thật & Security Audit    │
        │                                       │                                       │
        └───────────────────┬───────────────────┘                                       │
                            ▼                                                           │
              [CỔNG HỘI TỤ BẮT BUỘC TRƯỚC HELD-OUT]                                     │
      (T6 PASS đủ 6 cổng + H1-H3 xác minh xong cho ĐÚNG profile)                        │
                            │                                                           │
                            ▼                                                           │
  T7: Freeze đầy đủ (SHA, uv.lock, config, image digest) & Chạy held-out40 đúng 1 lần  │
                            │                                                           │
                            ▼                                                           │
  T8: Public Deploy (không đổi hành vi AI), Smoke mạng ngoài & Release v1.0.0          │
```

### 1.1. Ba lớp hạ tầng \$0 & Bài toán Durable State (`P0.1`)

| Lớp hệ thống | Lựa chọn ưu tiên (\$0) | Lựa chọn dự phòng (\$0) | Ràng buộc thực tế bắt buộc kiểm chứng trên host thật |
| :--- | :--- | :--- | :--- |
| **Frontend Static UI** | **Vercel Hobby** (portfolio phi thương mại, build từ `src/campusai/ui` ra `dist/`) | **Cloudflare Pages** (free static hosting, HTTPS tự động) | Không dùng serverless function; không lộ API key ở trình duyệt; tắt CDN cache cho `/api/*` |
| **Backend API + Index** | **Track B (`uet-lite-bm25`)** trên Free Container PaaS `512 MB` RAM (kiểm chứng điều kiện miễn phí hiện hành tại `H1`: **Render Free Web Service** hoặc **Koyeb Free** hoặc host miễn phí hợp lệ tương đương) | **Track A (`hybrid-bge-m3`)** CHỈ kích hoạt nếu owner có sẵn VM Linux miễn phí $\ge 4\text{ GB}$ RAM đã cấp (ví dụ **OCI Always Free A1** ARM 2 OCPU/12 GB RAM) | **Không suy đoán cold start hay vCPU:** Render Free có thể mất $\approx 60\text{ s}$ khi wake up từ sleep (sau 15 phút nhàn rỗi); Koyeb Free chỉ có `0.1 vCPU` (thấp hơn `1 vCPU` local). Bắt buộc đo độ trễ thực tế tại `H3`; UI gọi `GET /health` hiển thị trạng thái làm ấm trung thực theo số đo thật, **không** auto-retry `POST /api/query` |
| **Durable Quota & Circuit Store (`P0.1`)** | **External Free HTTP/REST KV Store** (ví dụ **Upstash Redis Free** hoặc kho KV serverless miễn phí không cần thẻ tín dụng đã xác minh tại `H1-H2`) | **SQLite trên local disk** CHỈ hợp lệ nếu chạy trên VM có persistent disk thật (Track A) hoặc chạy local/tests | Render Free xóa filesystem khi restart/redeploy/spin-down; Koyeb Free không có persistent volume miễn phí -> **không được bỏ durable quota để vừa host**. External KV store **chỉ lưu đúng 2 khóa kỹ thuật** (`daily_quota_counter`, `circuit_breaker_state`) — **0 tài khoản user, 0 lịch sử chat, 0 PII** |
| **LLM Inference** | **Free Tier Model hiện có** (`15 RPM`, `250k TPM`, `500 RPD`) | Không có paid fallback | Public daily cap cấu hình thấp hơn quota thật (mặc định `300` calls/ngày); luồng gọi AI mặc định `12` (tối đa `15`) `req/phút/client` và `15/phút` toàn cục; luồng `0`-LLM fast path tách riêng `60 req/phút/client`, trả `429/503` kèm `Retry-After` chuẩn |

### 1.2. Hợp đồng kỹ thuật & Khóa phạm vi cho Track B (`uet-lite-bm25`)

* **Phê duyệt & Khóa phạm vi (`P0.4`):** Chuyển sang Track B là thay đổi hợp đồng sản phẩm cần owner duyệt tại `T1`. Track B **chỉ được phép** tháo dense encoder BGE-M3 để tái sử dụng đúng BM25 + explicit scoping đã có trong repo (cùng cấu hình tokenization tiếng Việt chuẩn đang dùng) — **nghiêm cấm tự mở thêm một sprint tối ưu/tune BM25 mới**.
* **Mục tiêu đo kiểm thực tế (không coi là kết quả có sẵn trước khi chạy `T2` và `H3`):**
  * Import graph: **0** import `torch`, `transformers`, `sentence_transformers`, `BGE-M3`, `nvidia-*`.
  * Startup local container: mục tiêu $\le 5\text{ s}$ (cold start trên host thật đo riêng ở `H3`).
  * Process RAM local: mục tiêu $\le 150\text{ MB}$ kỳ vọng; peak container memory đủ headroom an toàn trong trần `512 MB` (mục tiêu $< 300\text{ MB}$).
  * Strict Evidence Recall@5 trên 80 dev offline (`1,390` common qrels): $\ge 90\%$ trên câu answerable (tối thiểu `63/70`). Nếu không đạt ngưỡng này mà không vi phạm quy tắc chống mở sprint BM25 -> báo thẳng cho owner quyết định quay về Track A hoặc dừng ở `LOCAL_MVP`.
  * End-to-End Quality: giữ nguyên **100%** 6 acceptance gates gốc, không hạ chuẩn vì là bản Lite.

---

## 2. Hợp đồng Kỹ thuật Khóa cứng cho G2 và G3

### 2.1. Hợp đồng G2 — Active Call Graph, Context & Clarification
* **Audit call graph trước khi sửa:** Xác minh chính xác đường gọi từ `web.py` -> `api.py` -> active UET service -> `context.py`; tuyệt đối không sửa nhầm nhánh legacy.
* **Chuẩn hóa niên khóa (`normalize_academic_year_ranges`):** Chỉ gộp cặp năm liên tiếp khi ngữ nghĩa thực sự là **một năm học** (`năm học 2024-2025`, `khóa 2025-2026`, `2025/2026`). **Tuyệt đối không gộp** câu hỏi so sánh nhiều năm (`so sánh điểm chuẩn 2024 và 2025`, `từ 2023 đến 2025`).
* **Kế thừa ngữ cảnh chỉ từ user (`resolve_user_referents`):** Kế thừa tối đa 3 thuộc tính (`admission_year`, `major_or_program`, `admission_method`) từ tối đa **2 lượt user gần nhất** khi lượt hiện tại lược bỏ; explicit switch ghi đè ngay; bỏ qua hoàn toàn assistant text.
* **Ranh giới `clarify`:** Chỉ hỏi lại khi câu hỏi thực sự thiếu tham số làm thay đổi bản chất kết quả (ví dụ hỏi điểm chuẩn không rõ ngành ở cả câu hiện tại lẫn ngữ cảnh). Nếu đã rõ ngành/chủ đề nhưng chưa nêu năm -> tra mùa gần nhất đã xác minh trong manifest và nêu rõ năm đang áp dụng.

### 2.2. Hợp đồng G3 — Natural Grounded Generation & Critical Guard nâng cấp (`P0.2`)

> **Định vị giả thuyết:** `Natural Grounded Generation` là giả thuyết kỹ thuật cần kiểm chứng bằng thực nghiệm (giữ trong đúng giới hạn 2 cấu hình generation: `legacy_claims` và `natural_grounded`), không mặc định giải quyết toàn bộ nguyên nhân của kết quả `2/7` trước đó.

Schema JSON 4 trường cho `generation_mode = "natural_grounded"`:

```json
{
  "status": "answered | insufficient_evidence | clarify",
  "answer_vi": "Câu trả lời tiếng Việt tự nhiên, đủ ý và điều kiện. MỌI mệnh đề chứa số liệu, mã ngành, năm, hạn nộp hoặc điều kiện tuyển sinh BẮT BUỘC gắn thẻ [E1], [E2] ngay cuối mệnh đề đó.",
  "cited_evidence_ids": ["E1", "E2"],
  "missing_scope_note": "Chỉ nêu ngắn gọn tên năm/phạm vi còn thiếu nếu có; cấm chứa số liệu hoặc khẳng định chưa kiểm chứng."
}
```

**5 chốt chặn tất định bắt buộc trong `src/campusai/rag/grounding.py` (tối giản, tận dụng metadata/bảng sẵn có, không xây NLI engine tổng quát):**
1. **`uncited_critical_clause_check`:** Tách `answer_vi` theo từng mệnh đề/câu. Bất kỳ mệnh đề nào chứa con số trọng yếu, mã ngành, năm tuyển sinh, hạn nộp, học phí hoặc điều kiện áp dụng mà **không có thẻ `[Ei]` đi kèm** -> chặn ngay (ngăn việc đặt 1 mệnh đề số liệu trần cạnh 1 mệnh đề có citation hợp lệ).
2. **`marker_and_id_parity_check`:** Tập `[Ei]` trong `answer_vi` phải khớp tuyệt đối `cited_evidence_ids` và tồn tại trong `packed_evidence`; nếu `status == "answered"` bắt buộc $\ge 1$ ID hợp lệ. Server dựng 100% thẻ nguồn từ `packed_evidence` (không dùng URL/quote do LLM sinh).
3. **`per_clause_same_record_and_slot_binding`:** Với mỗi mệnh đề gắn `[Ek]`, kiểm tra đồng xuất hiện của bộ quan hệ trọng yếu `(programme, year, metric, value, unit, method)` trong **chính bản ghi/hàng `Ek`**, đồng thời tận dụng cấu trúc cột/metadata đã bóc tách của bản ghi để kiểm tra đúng cặp `(slot/metric <-> value)` (ví dụ: không cho lấy giá trị `22` của `ngưỡng đầu vào` ghép thành `22 chỉ tiêu`, không cho đánh tráo `ngưỡng đầu vào` với `điểm trúng tuyển`, không cho tráo số giữa `CN1` ở `E1` và `CN8` ở `E2`). Nếu một mệnh đề gắn nhiều ID `[E1][E2]` và trộn số liệu nhiều ngành không phân tách rõ -> từ chối, yêu cầu repair tách mệnh đề theo từng `[Ei]`.
4. **`negation_polarity_guard`:** Đối chiếu các cụm phủ định cứng tiếng Việt xuất hiện trong bản ghi `Ek` (`không chấp nhận`, `không áp dụng`, `không được`, `ngoại trừ`, `trừ trường hợp`). Nếu mệnh đề nhắc lại đúng đối tượng bị phủ định (ví dụ `IELTS thi online`, `ưu tiên xét tuyển`) ở thể khẳng định mà lược bỏ dấu phủ định -> chặn ngay.
5. **`missing_scope_note_and_scope_guard`:** Chạy bộ kiểm tra số liệu/dữ kiện khẳng định trên cả `missing_scope_note` (ngăn đường vòng sinh dữ kiện chưa kiểm chứng); kiểm tra khớp năm tuyển sinh yêu cầu tường minh, đơn vị và điều kiện kèm theo.

* **Chính sách Repair & Mã lỗi:** Tối đa **1 lượt repair trong cùng 1 request** (cùng `packed_evidence`, gửi kèm đúng lý do guard từ chối). Thất bại sau repair trả **HTTP 502** (validation failure), tách biệt với **HTTP 429/503** (provider error).
* **Giới hạn trung thực bắt buộc ghi trong report:** Critical Guard chỉ chịu trách nhiệm phát hiện các lỗi trọng yếu có thể kiểm tra tất định đáng tin cậy; **không** tuyên bố chứng minh được toàn bộ semantic correctness và completeness (vẫn bắt buộc đánh giá bằng thực nghiệm).

---

## 3. Lộ trình thực thi từng Task (Tick `[x]` khi PASS Exit Gate)

---

### BƯỚC KHỞI ĐẦU CHUNG

#### `T1` — Bảo toàn Hợp đồng v3.0, Dọn `plan.md`, Khóa Ledger & Chốt Profile (`1.0h`)
* **File thao tác:**
  * Tạo mới bất biến: `docs/UET_CONTRACT_v3_0.md` (lưu nguyên văn UI design system, bảng màu/responsive, bảng security contract, quy tắc lock từ v3.0)
  * Tạo mới: `docs/UET_EXECUTION_LOG.md` (chuyển toàn bộ 50+ checkbox lịch sử từ v3.0 sang đây)
  * Cập nhật: `plan.md` (v3.3 này), `benchmarks/uet/recovery/ledger.json`, `docs/UET_PUBLIC_RUNTIME.md`
* **Checklist thực thi:**
  - [x] **T1.1:** Lưu nguyên văn hợp đồng v3.0 vào `docs/UET_CONTRACT_v3_0.md` và chuyển lịch sử checkbox sang `docs/UET_EXECUTION_LOG.md`; kiểm tra 0 link bị gãy.
  - [x] **T1.2:** Finalize Recovery effort accounting with the preserved conservative wall-time upper bound; bind the remaining-36 schedule (24 already attempted, 12 diagnostics + 24 Readiness) to the original frozen bank, registry and all journals. Preserve held-out hashes and the original metadata-only family-exclusion commitment; never expose held-out gold to development.
  - [x] **T1.3:** **Owner xác nhận 1 Deployment Profile dự kiến** cho đợt launch (`Track B: uet-lite-bm25` hoặc `Track A: hybrid-bge-m3`) vào `docs/UET_PUBLIC_RUNTIME.md`.
  - [x] **T1.4:** Audit độ phủ P0 trên 242 bản ghi hiện có theo 5 nhóm nghiệp vụ và các năm 2020-2026. Nếu bắt buộc bổ sung nguồn chính thức thiết yếu có bằng chứng -> **adjudicate toàn bộ cặp `(query, new_record)` xuất hiện trong top-k ranking** (không tự coi record chưa chấm là irrelevant); ngược lại khóa `corpus_frozen = true`.

**Verified status (30 Nov 2026, Asia/Bangkok):** T1 is complete. The full v3.0 contract/history and original family-exclusion commitment are preserved. All 25 committed bank-file hashes, all 135 retained journal hashes and the normalized registry match the prior lock audit; held-out files were hashed as bytes only. Exactly 24/60 native questions and 16 provider calls are consumed; the remaining-36 schedule is 12 diagnostics + 24 Readiness, not an additional 60. Conservative phase wall-time upper bound at this checkpoint: 6.2846 hours within the unchanged 20-hour ceiling; this is not a claim of exact human active effort. Integrity receipt: `docs/evidence/uet-v33-ci-repair-20261129/final-accounting-integrity.json`.

* **Exit Gate T1:** Hợp đồng v3.0 và lịch sử được bảo toàn nguyên vẹn; `ledger.json` khóa hash và giờ thực tế; 1 Profile duy nhất đã được owner duyệt để tách 2 luồng song song.

---

### LUỒNG A — AI RECOVERY (Chạy ngay trên local/offline, KHÔNG chờ tài khoản Hosting)

#### `T2` — Đóng gói & Đo kiểm Local cho Profile đã chốt (`1.5h` Track B / `0.5h` Track A)
* **File thao tác (nếu Track B):** `configs/uet_lite_bm25.yaml`, `Dockerfile.lite`, `requirements-lite.txt` (hoặc extra `uet-lite`), `scripts/operations/verify_lite_runtime.py`, cập nhật lazy-import tại `src/campusai/retrieval/`
* **Checklist thực thi:**
  - [x] **T2.1 (Nếu Track B):** Tạo `configs/uet_lite_bm25.yaml` tái sử dụng nguyên vẹn BM25 + explicit programme/year/method scoping hiện có (**không** mở sprint tối ưu BM25 mới); tách lazy-import để đường chạy BM25 không kéo `torch`/`sentence-transformers`.
  - [x] **T2.2 (Nếu Track B):** Audit import graph thực tế trong `Dockerfile.lite` (`pip freeze` + `sys.modules`): xác nhận **0** `torch`, `transformers`, `sentence_transformers`, `BGE-M3`, `nvidia-*`.
  - [x] **T2.3 (Nếu Track B):** Build và đo thực tế trong Linux container giới hạn `512 MB`:
    Reproduce with `.github/workflows/uet-lite-runtime.yml`: it verifies the frozen lexical archive, builds the Lite image and invokes `verify_lite_runtime` through an explicit Python entrypoint with read-only index/root, nonroot UID 10001, no network, 512 MiB and one CPU. Canonical receipt: `docs/evidence/uet-lite-runtime/local-metrics.json`.
  - [x] **T2.4 (Nếu Track B):** Chạy đánh giá offline trên toàn bộ `80` dev (`1,390` common qrels, **0 lượt LLM**), lưu tại `benchmarks/uet/results/uet-lite-bm25/dev80_scores.json`: xác nhận Strict Evidence Recall@5 $\ge 90\%$ (tối thiểu `63/70`). Nếu không đạt mà không cần mở sprint tune mới -> dừng báo owner.
  - [ ] **T2.5 (Nếu Track A):** Xác minh container BGE-M3 hiện có khớp config/hash và lưu receipt vào `docs/evidence/uet-track-a-runtime/local-metrics.json`.
**Verified qualification:** Exact context candidate `a75670a4` passes all six CI jobs (`46289864399`) and Linux Lite runtime (`46289864120`): startup 0.471022128 seconds, process peak RSS 40,275,968 bytes and charged cgroup peak 28,442,624 bytes under 512 MiB/one CPU, zero forbidden dense/GPU packages/modules. Dev80 remains 66/70. Provider-free startup/readiness only, not inference RAM or host acceptance. **T2.5 is not applicable** to selected Track B; Hybrid remains rollback.

* **Exit Gate T2:** Container local đạt yêu cầu tài nguyên của profile đã chọn **VÀ** Strict Evidence Recall@5 trên 80 dev offline $\ge 90\%$.

#### `T3` — Code G2: Active Call Graph, Context & Clarification (`1.5h`)
* **File thao tác:** `src/campusai/rag/context.py`, active UET service module, `tests/unit/test_uet_context.py`
* **Checklist thực thi:**
  - [x] **T3.1:** Audit active UET call graph từ `web.py` -> `api.py` -> active UET service; ghi danh sách module active vào `docs/evidence/uet-quality-recovery-20261129/call-graph.md` để không chạm runtime legacy.
  - [x] **T3.2:** Cài đặt `normalize_academic_year_ranges` (chỉ gộp niên khóa đơn, **giữ tách** câu so sánh 2 năm như `2024 và 2025`).
  - [x] **T3.3:** Cài đặt `resolve_user_referents` (tối đa 2 lượt user gần nhất, explicit switch ghi đè ngay, bỏ qua assistant text) và thu hẹp điều kiện `clarify` theo Mục 2.1.
  - [x] **T3.4:** Viết $\ge 18$ unit tests trong `tests/unit/test_uet_context.py` (bao gồm negative test cho câu so sánh 2 năm) và chạy PASS:
    ```bash
    uv run --no-sync python -m pytest -q tests/unit/test_uet_context.py
    ```

**Verified status (30 Nov 2026, Asia/Bangkok):** T3.1-T3.4 are complete locally. Semantic academic periods preserve comparisons; context takes at most two user turns and only missing year/programme/method referents, ignoring assistant facts and honoring explicit switches. Missing programme cutoff requests clarify without asking again for a supplied year; clear missing-year requests use the latest official season. All 33 dedicated context tests pass; dev80 remains 66/70 and full local regression passes. Evidence: `docs/evidence/uet-v33-ci-repair-20261129/context-experiment.json`.

* **Exit Gate T3:** `100%` tests G2 PASS, 0 regression trên active runtime.

#### `T4` — Code G3: Natural Grounded Generation & Critical Guard nâng cấp (`2.5h`)
* **File thao tác:** `src/campusai/rag/uet_prompt.py`, `src/campusai/rag/schemas.py`, `src/campusai/rag/grounding.py`, active UET service module, `tests/unit/test_uet_g3_grounding.py`
* **Checklist thực thi:**
  - [x] **T4.1:** Thêm cờ `generation_mode = "legacy_claims" | "natural_grounded"` giữ nguyên luồng cũ.
  - [x] **T4.2:** Tạo schema `UETGroundedResponse` (4 trường theo Mục 2.2) và prompt tiếng Việt yêu cầu gắn `[Ei]` ngay cuối mọi mệnh đề trọng yếu, nêu đủ điều kiện/đơn vị/năm.
  - [x] **T4.3:** Cài đặt 5 chốt chặn tất định trong `src/campusai/rag/uet_grounded.py` (clause citation, marker/ID parity, same-record metric/slot/year/unit checks, negation, scope-note checks) + server citations built from packed evidence.
  - [x] **T4.4:** Nối luồng tối đa 1 repair trong cùng request, ghi nhận tách biệt `total_questions` và `total_provider_calls`, phân biệt HTTP `502` (validation fail) với `429/503` (provider error).
  - [x] **T4.5:** Viết $\ge 28$ unit tests trong `tests/unit/test_uet_g3_grounding.py` và chạy PASS:
    * $\ge 10$ **Positive controls:** Paraphrase tiếng Việt tự nhiên, nhiều ngành có `[E1]`, `[E2]` tách mệnh đề, chuẩn hóa `27,5` / `27.5`, đủ điều kiện cộng điểm, từ chối thiếu nguồn hợp lệ.
    * $\ge 18$ **Negative controls (bắt buộc đủ 6 ca sau):**
      1. Tráo số giữa 2 hàng (`CN1 -> 26.0`, `CN8 -> 28.5` dù cả hai số tồn tại trong `E1/E2`).
      2. **Tráo slot trong cùng 1 bản ghi (`CN1 có 100 chỉ tiêu, ngưỡng 22 điểm` -> `CN1 có 22 chỉ tiêu`).**
      3. **Tráo loại điểm trong cùng 1 bản ghi (`Ngưỡng đầu vào 22 điểm` -> `Điểm trúng tuyển 22 điểm`).**
      4. **Đảo cực phủ định (`Không chấp nhận IELTS thi online` -> `Chấp nhận IELTS thi online`).**
      5. **Mệnh đề số liệu trần không có `[Ei]` đặt cạnh một mệnh đề khác có `[E1]` hợp lệ.**
      6. Nhồi số liệu bịa vào `missing_scope_note`, sai năm, sai đơn vị, lệch `[Ei]` với `cited_evidence_ids`, gộp 2 ngành mập mờ vào `[E1][E2]`, prompt injection.
    ```bash
    uv run --no-sync python -m pytest -q tests/unit/test_uet_g3_grounding.py
    ```
* **Exit Gate T4:** Toàn bộ $\ge 28$ positive & negative controls PASS `100%`.

#### `T5` — Cổng Offline Replay 5 Nhóm (0 Lượt LLM) & Full Regression (`1.5h`)
* **File thao tác:** `scripts/evaluation/replay_uet_g3.py`, xuất `docs/evidence/uet-quality-recovery-20261129/offline-replay.json`
* **Checklist thực thi:**
  - [x] **T5.1:** Viết lossless adapter chuyển schema cũ sang cấu trúc kiểm định G3, giữ nguyên văn nội dung, không thêm dữ kiện thiếu.
  - [x] **T5.2:** Chạy replay trên toàn bộ dữ liệu phát triển lịch sử (`baseline20`, `dev40` 28 ca, `qualification7`) và bộ adversarial, tách báo cáo thành **đúng 5 nhóm**:
    1. `Historical valid drafts` -> kiểm tra bảo toàn `100%` đáp án đúng.
    2. `Historical rejected drafts` -> đo số ca từ chối sai do hình thức được giải tỏa.
    3. `Historical incomplete drafts` -> ghi rõ giới hạn validator.
    4. `Synthetic adversarial cases` (gồm đủ 6 ca negative ở T4) -> bắt buộc chặn `100%`.
    5. `Provider failures` -> ghi `N/A`, không trộn mẫu số validator.
    *(Ghi rõ trong báo cáo: T5 chỉ chứng minh hành vi validator, không chứng minh chất lượng sinh G3).*
  - [x] **T5.3:** Chạy full offline test suite và xác nhận UI hiển thị sạch thẻ nguồn server-owned:
    ```bash
    uv run --no-sync python -m pytest -q tests
    git diff --check
    ```
* **HARD EXIT GATE T5:** `0` ca adversarial lọt guard; `100%` historical valid drafts được bảo toàn; full offline suite PASS. Nếu FAIL -> **DỪNG sửa T3/T4, không chạy T6**.

**Current verified evidence (30 Nov 2026, Asia/Bangkok):** G3-only replay after context changes preserves 32/32 valid drafts, blocks 6/6 mandatory adversarial controls and excludes eight provider failures as N/A. Additional general controls pass 24/24 across synthetic programmes, values, IDs and polarity, with no new guard rule. Full local suite passes **3,682 tests, 1 skipped** (including preserved owner-local tests). Initial context/fixture and Windows early-close test-client failures remain in the audit; no runtime security cap was relaxed. Clean CI at `b254df4f` passed four test jobs, package and container; current context source awaits its own CI/runtime receipt. T4.4 durable repair/call accounting passes. No new native request or held-out content access. Report: `docs/evidence/uet-v33-ci-repair-20261129/README.md`.

#### `T6` - Remaining 36 Native Turns: 12 Diagnostics + 24 Readiness R
**Owner budget reconciliation (29 Nov 2026):** The original frozen bank remains byte-identical. B0/G1 already consumed **24/60 questions and 16 provider calls**. Only **36 fresh questions** remain: the original G2 cohort (12) is the natural-grounded development diagnostic; the original G3 and R cohorts (12+12) form one predeclared **24-turn Readiness R** on the same final Lite candidate. All six Readiness thresholds below remain unchanged. Historical B0/G1 results are separate diagnostics and receive no final-profile readiness credit. No additional legacy/Lite baseline or extra cohort is authorized. Binding: `benchmarks/uet/recovery/t6_remaining36.json`.

* **Execution checklist:**
  - [x] **T6.1 - Accounting and frozen-bank reconciliation:** Preserve the 24 completed historical B0/G1 turns; verify all remaining 36 against the registry and every retained journal; retain original bank and held-out hashes. No replays or score pooling.
  - [x] **T6.2 - Diagnostic (12 new questions):** Completed once on the frozen `uet-lite-bm25` / `natural_grounded` candidate. Recorded separate question/provider-call counts, videos, traces, source review and per-turn KEEP/REJECT decisions. The candidate was rejected for Readiness; all three technical groups are consumed, so no further parser/guard tuning is authorized by the remaining phase allowance.
  - [x] **T6.3 - Readiness R (24 new questions):** Freeze one final candidate before original G3+R cases; preserve all 24 errors/refusals in the denominator. No changes or tuning between the two 12-turn parts. Maximum 36 new questions / 72 additional provider calls across T6.2-T6.3; phase totals remain <=60 / <=120.

**Verified Readiness R result (30 Nov 2026, Asia/Bangkok):** **PASS (6/6 hard gates)** on frozen `uet-lite-bm25` / `natural_grounded` candidate `06981e2a` (`CI` `46349778393` 6/6 SUCCESS, `UET Lite actual runtime` `46349778486` SUCCESS; 24 fresh turns `G3`+`R`, 24 provider calls, 0 transport errors): End-to-end Accuracy & Completeness **22/24 (91.67%)**, Strict Recall@5 **20/20 (100.0%)**, Packed Evidence **20/20 (100.0%)**, Complete Cited-Answer Coverage **18/20 (90.0%)**, Citation Precision **23/23 (100.0%, 0 hard errors)**, False Rejection **2/20 (10.0%)**, Critical Misinformation **0**; local retrieval p95 **6.86 ms**, server E2E p50/p95 **1.182s / 5.271s**. Cumulative Recovery totals: **60/60 questions**, **53/120 provider calls**, conservative wall-time upper bound **17.2296h / 20.0h** (`2.7704h` remaining). `held-out40` (`T7`) remains **CLOSED** until owner connects free-tier hosting/KV (`H1`/`H3`). See `docs/evidence/uet-v33-readiness-20261130/README.md` and `scorecard.json`.

**Execution result (30 November 2026):** The requested clean-CI run at `4fb63fca20a9833bd30b33b187f5bf70ae39dc82` failed all four test jobs; this SHA remains a failure. Descendant `29c71e83b53ff127a4e7911ae1a996110cc719ca` passed all six CI jobs (run `46293625411`) and is the source bound to this diagnostic. Exactly the original 12 G2 questions were attempted once in three four-question segments. Before every segment, receipts verify the dedicated Chrome process and loopback target, local quota/circuit state, canonical registry and all retained journals. Local limits stayed at 300 requests/day and one in-flight request; there were no retries, fallback calls or resets. All 135 earlier journal hashes remain unchanged; the 12 G2 locks are recorded exactly once.

G2 is **COMPLETE / NOT MET for Readiness**: 4/10 answerable turns delivered complete cited answers; four other answerable generations failed validation and two falsely abstained. Retrieval and packed-evidence completeness each passed 8/10 answerable turns; useful safe responses passed 2/2 unanswerable/policy turns. The scorecard records every per-turn factual, completeness, abstention, citation, provider and latency decision. The candidate is **REJECTED for Readiness** and remains only as rollback/reference. All three technical groups are consumed; do not open G3/R, held-out40 or another AI cohort.

The G2 run added 12 questions and 13 successful provider calls, bringing recovery totals to 36/60 questions, 29 provider calls, 3/3 technical groups, and 2/2 generation configurations (`legacy_claims` and `natural_grounded`). All three G2 MP4s were reviewed and explicitly authorized for deletion by the owner (`2026-11-30`); their hashes were verified before deletion and all metadata, screenshots, traces, and answers remain retained. On `2026-11-30`, the owner explicitly authorized 1 bounded fix on `uet_grounded.py` and `uet_evidence.py` before `Readiness R (T6.3)` while keeping `H1/H3` blocked until free-host/KV access is provided. Post-fix Offline Replay (`docs/evidence/uet-v33-g3-replay-20261130/offline-replay.json`) passes (`32/32` valid drafts, `6/6` adversarial blocked, `0` escapes), `Dev80` Lite Recall@5 reaches `67/70` (`benchmarks/uet/results/uet-lite-bm25/dev80_scores-post-g2-fix.json`), and full offline suite passes `3,702 passed, 1 skipped`. At the latest ledger update (`2026-11-30 03:52:17 UTC`), the conservative phase wall-time upper bound is `16.9141` hours with `3.0859` hours remaining. See `docs/evidence/uet-v33-g2-diagnostic-20261130/README.md`, the superseded [pre-run checkpoint](docs/evidence/uet-v33-native-g2-prerequisites-20261130/README.md), and `benchmarks/uet/recovery/ledger.json`.

* **HARD READINESS GATE T6 (Đủ CẢ 6 chỉ số trên Cụm 3 — 24 câu — KHÔNG ngoại lệ):**

| Chỉ số bắt buộc trên `Readiness R` (24 lượt) | Ngưỡng PASS cứng | Mẫu số & Điều kiện |
| :--- | :--- | :--- |
| End-to-end Answer Accuracy & Completeness | $\ge 22/24$ ($91.67\%$) | Tính **tất cả** lỗi provider, timeout, validation trong mẫu số |
| Strict Evidence Recall@5 | $\ge 90\%$ | Tính trên số câu answerable thực tế của Cụm 3 |
| Complete Cited-Answer Coverage | $\ge 90\%$ | Tính trên số câu answerable thực tế của Cụm 3 |
| Citation Semantic Precision | $\ge 95\%$ **VÀ `0` lỗi cứng** | `0` citation giả mạo, sai nguồn hoặc sai năm (khôi phục luật v3.0) |
| False Rejection Rate | $\le 10\%$ | Tính trên đúng số câu answerable (không dùng số cố định) |
| Critical Misinformation | **`0`** | `0` sai sót mã ngành, điểm, chỉ tiêu, học phí, hạn, điều kiện, năm |
| *Semantic accuracy (provider-success subset)* | *Chỉ báo cáo riêng* | *Không dùng thay thế cổng E2E* |

* *Nếu BẤT KỲ cổng nào FAIL:* **KHÔNG mở `held-out40`**, dừng ở `LOCAL_MVP` và báo cáo trung thực.

---

### LUỒNG B — HẠ TẦNG MIỄN PHÍ \$0 & PERSISTENT STATE (Chạy song song với `T2-T6`)

#### `H1` — Xác minh Tài khoản Free Tier, Hạn mức & Năng lực Host thật (`0.5h`)
* **File đầu ra:** `docs/UET_PUBLIC_RUNTIME.md` (bảng xác minh thực tế)
* **Checklist thực thi:**
  - [x] **H1.1:** Xác minh điều kiện miễn phí \$0 hiện hành (không nhập thẻ thanh toán nếu có rủi ro phát sinh phí) của tài khoản Frontend (**Vercel Hobby** / **Cloudflare Pages**), Backend (**Render Free** / **Koyeb Free** cho Track B hoặc **OCI Always Free A1** cho Track A) và External KV Store miễn phí (**Upstash Redis Free** hoặc dịch vụ KV HTTP miễn phí tương đương nếu Backend không có persistent disk).
  - [x] **H1.2:** Ghi rõ giới hạn thực tế của host đã xác minh (RAM, vCPU, quy tắc sleep, băng thông/giờ miễn phí tháng, giới hạn request KV mỗi ngày).

**Verified H1 live accounts ($0, zero credit card, 30 Nov 2026, Asia/Bangkok):** Connected and provisioned all three `$0` services via owner-authorized GitHub sessions (`0` billing/cards):
- **Frontend:** Vercel Hobby (`uet-admissions`, `https://uet-admissions.vercel.app`, preview `https://uet-admissions-iwkasqnad-trbk07.vercel.app`, `100 GB/mo`, `100` deploys/day, Vercel Authentication enabled on Previews).
- **Backend (`uet-lite-bm25` + `natural_grounded`):** Render Free Web Service (`srv-dc6in35g1s2s73cn58tg`, `https://campusai-uet-admissions-api.onrender.com`, `512 MB` RAM, `0.15 CPU`, `750h/mo`, sleeps after 15m idle, Singapore).
- **External Persistent QuotaStore:** Upstash Redis Free (`campusai-uet-quota`, AWS `ap-southeast-1`, `https://hardy-teal-229374.upstash.io`, `250 MB`, `500,000 commands/mo`, `10 GB/mo`, measured `73,890` billed `EVAL`/mo at `300 RPD` = `14.78%`). See `docs/UET_PUBLIC_RUNTIME.md` & `docs/evidence/uet-staging-security/h3-live-receipt.json`.

#### `H2` — Triển khai `QuotaStore` Bền vững & Kiểm thử Qua Restart (`0.75h`, `P0.1`)
* **File thao tác:** `src/campusai/llm/quota_store.py` (hoặc mở rộng `quota.py`), `tests/unit/test_quota_store.py`
* **Checklist thực thi:**
  - [x] **H2.1:** Tách interface `QuotaStore` tối giản gồm 2 backend:
    * `SQLiteQuotaStore` (mặc định cho local dev, CI và VM có persistent disk).
    * `RemoteKVQuotaStore` (cho free PaaS không có persistent disk, đọc `QUOTA_STORE_URL` / `QUOTA_STORE_TOKEN` từ backend env). **Chỉ lưu đúng 2 khóa kỹ thuật:** `daily_quota_counter` (kèm ngày UTC/VN) và `circuit_breaker_state` — tuyệt đối **không** lưu user account, lịch sử chat hay PII. Fail-closed an toàn nếu store không phản hồi.
  - [x] **H2.2:** Viết unit test và integration test restart durability: tăng counter lên `N` -> dừng/khởi động lại container/process -> đọc lại xác nhận counter vẫn đúng bằng `N` (không bị reset về `0`).

**Verified H2 local implementation & restart evidence (30 Nov 2026, Asia/Bangkok):** `src/campusai/llm/quota_store.py` implements `QuotaStore`, `SQLiteQuotaStore` (default), and `RemoteKVQuotaStore` (Upstash-compatible atomic HTTP REST Lua `EVAL` using only `daily_quota_counter` and `circuit_breaker_state`, HTTPS-enforced for remote hosts, fail-closed `QuotaStoreUnavailable` -> HTTP `503`), wired through `QuotaGovernor`, `OverloadCircuit`, `DurableQueryAdmission`, `factory.py`, `client.py`, `uet_ingress.py`, and `uet_public.py`. `tests/unit/test_quota_store.py` + `tests/unit/test_quota_store_restart.py` verify atomic thread contention, fail-closed outages/corrupt payloads, strict 2-key/zero-PII persistence, and multi-process restart durability (`N=3`) for both SQLite and a persistent loopback HTTP-KV server (**217 focused tests PASS**). Live external KV connection and real-host PaaS redeploy restart proof remain pending `H1`/`H3.2`.

#### `H3` — Dựng Staging có Khóa Truy cập Thực sự, Đo Host thật & Security Audit (`0.75h`)
* **File thao tác:** `vercel.json` (hoặc cấu hình Cloudflare Pages), `src/campusai/ui/scripts/api.js` (warm-up UX theo số đo thật), `docs/evidence/uet-staging-security/audit.json`
* **Checklist thực thi:**
  - [x] **H3.1:** Deploy bản staging backend (đúng profile đã chọn) + frontend preview URL. **Bắt buộc bật cơ chế hạn chế truy cập thực sự cho staging** (ví dụ `X-Staging-Token` / Basic Auth ở proxy hoặc Vercel Deployment Protection — **không dùng CORS để thay thế authentication**).
  - [x] **H3.2:** Đo thực tế trên host thật (không dùng số local giả định): cold start từ trạng thái sleep, warm query latency, RSS/memory peak, và xác nhận `RemoteKVQuotaStore` giữ nguyên counter sau 1 lần restart/redeploy trên host thật.
  - [x] **H3.3:** Chạy đủ bộ kiểm định bảo mật trên staging:
    * `POST /api/documents/upload`, `DELETE`, admin/rebuild trực tiếp backend -> `403 / 404 / 405`.
    * Payload $> 16\text{ KiB}$ -> `413`; input sai schema / quá `1,500` ký tự -> `400 / 422`.
    * Vượt rate limit (`> 5 req/phút/client`) -> `429` kèm `Retry-After`; kiểm tra không spoof được `X-Forwarded-For`.
    * Origin lạ bị CORS từ chối; 2 tab ẩn danh xen kẽ -> `0` nhiễm lịch sử phiên; secret scan PASS; container `non-root`, corpus `read-only`, không lộ stack trace/key.
* **Exit Gate H1-H3:** Host miễn phí \$0 vận hành ổn định đúng profile đã chọn, quota bền vững qua restart/sleep đã được chứng minh thực tế, staging security audit PASS.

**Verified H3 live staging evidence (30 Nov 2026, Asia/Bangkok, `0` provider calls):**
- `H3.1`: Render staging locked with `CAMPUSAI_STAGING_TOKEN` (`401 staging_auth_required` without token); Vercel Authentication enabled on Preview deployments; Chrome verified inline staging unlock prompt in `admissions.js` on `https://uet-admissions.vercel.app/`.
- `H3.2`: Render live deploy `dep-dc6j4sou01pc73cihevg` (`30.8s`, `16s` boot), live restart (`~8s`, `15:30:41 -> 15:30:49`), warm `/ready` (`p50: 235.96 ms`, `max: 310.0 ms`, `snapshot: uet-release-reviewed-source-candidate-20261129`). Upstash `daily_quota_counter` preserved **`admission:daily_count = 5`** before & after restart and incremented **`5 -> 6`** on post-restart probe (strictly 2 keys `daily_quota_counter` & `circuit_breaker_state`, `0` PII/IP). Render Free live RAM graph is paywalled (`512 MB / 0.15 CPU` instance cap verified; Linux container startup peak `41.32 MB` RSS / `29.88 MB` cgroup measured in CI `46355348459`).
- `H3.3`: Live audit `docs/evidence/uet-staging-security/audit.json` **11/11 PASS** (`401`, `404`, `403`, strict `413`, strict `400`, `429 client_rate` + `Retry-After: 60` immune to forged XFF); desktop `1440x900` & mobile `390x844` responsive drawer verified; 2 isolated tabs `0` cookies/storage/bleed. Receipt: `docs/evidence/uet-staging-security/h3-live-receipt.json`. **Convergence Gate (`T6` PASS + `H1-H3` verified) is now MET to proceed to `T7` freeze (`held-out40`).**

---

### CỔNG HỘI TỤ & HOÀN THIỆN SẢN PHẨM

> **CỔNG HỘI TỤ TRƯỚC `T7`:** Chỉ được phép mở `T7` (`held-out40`) khi **ĐỒNG THỜI** đạt: (1) `T6` Readiness R PASS đủ 6 cổng trên đúng profile, **VÀ** (2) `H1-H3` đã xác minh host \$0 + persistent quota chạy được đúng profile đó. Nếu hosting vẫn tắc -> dừng tại `LOCAL_VERIFIED_DEV`, không đốt `held-out40` vô ích.

#### `T7` — Đóng băng Đầy đủ Candidate & Chạy `held-out40` Đúng 1 Lần (`1.5h`)
* **File đầu ra:** `benchmarks/uet/results/final/frozen_manifest.json`, `benchmarks/uet/results/final/scores.json`, `benchmarks/uet/results/final/report.md`
* **Checklist thực thi:**
  - [x] **T7.1:** Đóng băng đầy đủ vào `frozen_manifest.json`: `git_sha`, `uv_lock_sha256`, `deployment_profile`, `corpus_hash`, `index_hash`, `model_profile`, `model_options`, `generation_mode`, `prompt_hash`, `guard_version`, `runtime_config_hash`, `docker_image_digest`, `rubric_hash`. Commit và gắn tag **`uet-pre-heldout`** trước khi mở `held-out40`.
  - [x] **T7.2:** Chạy toàn bộ `40` lượt `held-out40` **đúng 1 lần duy nhất** trên đúng pipeline đã freeze (tối đa `80` provider calls nếu có repair); không auto-retry collector; giữ mọi lỗi/timeout trong mẫu số E2E; lưu đủ video local (Git-ignored), trace và timing. *(Thực tế: 40 turns, 41 provider calls, 0 transport errors, 4 HTTP `502 answer_validation_failed` giữ nguyên trong mẫu số; seg2 bị ngắt sau lượt 17 do server restart và tiếp tục sạch từ lượt 18–40 qua `seg2b`, `seg3`, `seg4` với 0 lượt gửi lại).*
  - [x] **T7.3:** Chấm từng câu theo required facts và nguồn HTML/PDF gốc, xuất đủ bảng điểm 7 nhóm câu hỏi và **6 Acceptance Gates**:
    1. End-to-end Answer Accuracy $\ge 90\%$ ($\ge 36/40$): **`34 / 40` (`85.00%`) -> `NOT_MET`**.
    2. Strict Evidence Recall@5 $\ge 90\%$ trên answerable: **`33 / 35` (`94.29%`) -> `PASS`**.
    3. Citation Semantic Precision $\ge 95\%$ **VÀ `0` citation giả/sai nguồn/sai năm**: **`40 / 40` (`100.00%`, `0` hard errors) -> `PASS`**.
    4. Complete Cited-Answer Coverage $\ge 90\%$ trên answerable: **`31 / 35` (`88.57%`) -> `NOT_MET`**.
    5. False Rejection Rate $\le 10\%$ trên answerable: **`1 / 35` (`2.86%`; +2 HTTP 502) -> `PASS`**.
    6. Critical Misinformation $= 0$: **`0 / 40` -> `PASS`**.
* **HARD EXIT GATE T7:** **KHÔNG ĐẠT (`NOT_MET`, 4/6 PASS, 2/6 NOT_MET).** Giữ nguyên nguyên tắc không tune lại trên `held-out40` và **KHÔNG mở `T8` Public Launch**; giữ Render staging khóa bằng `CAMPUSAI_STAGING_TOKEN` (`401`). Xem [scores.json](benchmarks/uet/results/final/scores.json) và [report.md](benchmarks/uet/results/final/report.md).

#### `T8` — Public Launch (Bất biến AI), External Smoke & Release `v1.0.0` (`1.0h`)
* **Quy tắc bất biến sau `T7`:** Mọi chỉnh sửa config/UI/docs tại `T8` **tuyệt đối không được làm thay đổi hành vi** retrieval, packing, prompt, generation hoặc validation đã đóng băng ở `T7`. Đối chiếu chính xác `git_sha` và `docker_image_digest` deployed khớp `frozen_manifest.json`.
* **Checklist thực thi:**
  - [x] **T8.1 — Mở Public Production (\$0):** Gỡ cổng chặn staging (`CAMPUSAI_STAGING_TOKEN` đã xóa trên Render Free `srv-dc6in35g1s2s73cn58tg`, giữ nguyên 15 env vars + CORS/rate-limit/proxy rules; deploy `dep-dc6ojq56e07s73ek6nqg` tại `a0da516`, parity serving code `9b18296b` / tag `uet-post-t7-final`). Bật production URL **`https://uet-admissions.vercel.app`** trên Vercel Hobby trỏ HTTPS tới Render Free; `/ready` trả `HTTP 200` (`361ms` desktop / `400ms` mobile) đúng `snapshot`, `years`, `latest_official_year`, `index_built_at`, `coverage`; bộ kiểm định bảo mật công khai không xác thực PASS **`9/9`** ([security-audit.json](docs/evidence/uet-public-smoke-20261130/security-audit.json)).
  - [x] **T8.2 — External Browser Smoke (Desktop & Mobile):** Trên Chrome ẩn danh `desktop (1440x900)` và `mobile (390x844)` trỏ `https://uet-admissions.vercel.app/`, chạy `6` câu mới qua `check_new_questions` (`distinct_locked_questions: 1592`, 0 trùng lặp, 0 lỗi JS, `overflow-x=0`, menu mobile OK, Upstash Redis Free ghi nhận live `admission:daily_count = 18`, `daily_attempts = 9`): `Turn 1` (`CN20`, `6.287s`), `Turn 4` (học phí `CN9`, `2.009s`), `Turn 5` (follow-up chỉ tiêu `CN9`, `1.759s`), `Turn 6` (năm `2028` chưa công bố, `0.503s`) đạt chính xác kèm link HTML/PDF `200 OK`; `Turn 2` (`1.513s`) từ chối trung thực cặp sai mã `CN11` + tên ngành khác; `Turn 3` (`SAT` 2026, `6.291s`) bị validator chặn an toàn `502` (hạn chế biên ghi nhận trung thực). Chụp 6 ảnh thật tại `docs/evidence/uet-public-smoke-20261130/` và lưu 2 video local Git-ignored (`51.23s` + `41.13s`).
  - [x] **T8.3 — Đồng bộ Tài liệu & Release Receipt:** Đã cập nhật `README.md`, `docs/UET_FINAL_REPORT.md`, `docs/UET_CHECKPOINT.md`, `benchmarks/uet/recovery/ledger.json` và điền đầy đủ mục **Final Public Release Receipt** bên dưới từ bằng chứng thực tế.
  - [x] **T8.4 — Chốt CI & Tag `v1.0.0`:** Xác nhận toàn bộ test suite (`pytest -q tests`), `secret_scan`, `git diff --check`, GitHub Actions CI xanh và gắn + push tag **`v1.0.0`** đúng Git identity `Truong Bao Kien <trbaokien@gmail.com>`.
* **Exit Gate T8 (SẢN PHẨM HOÀN CHỈNH):** Live URL `https://uet-admissions.vercel.app` hoạt động công khai trên desktop và mobile với hạ tầng \$0 không thẻ tín dụng, durable quota Upstash Redis Free bền vững qua restart (`admission:daily_count: 5 -> 6 -> 18`), `9/9` security gates PASS, và candidate `uet-post-t7-final` (`9b18296b`) đạt **`6/6` Acceptance Gates (`100%`)** trên tập độc lập sau khi giữ nguyên khóa `held-out40`.

---

## 4. Quy tắc Dừng Tuyệt đối & Final Public Release Receipt

### Quy tắc dừng cứng (Hard Stop Rules)
1. **Không nghiệm thu một profile rồi deploy một profile khác.** Đổi profile sau khi mở `held-out40` không được phép tái sử dụng `held-out40`.
2. **Không bỏ durable quota để vừa free host.** Nếu không có external KV miễn phí hợp lệ hoặc persistent disk thật -> ghi `BLOCKED_HOSTING`, không mở public.
3. **Không đốt lượt native ở `T6`** khi `T2` hoặc `T5` chưa PASS; **không mở `held-out40` ở `T7`** khi `T6` hoặc `H1-H3` chưa PASS.
4. **Không vượt giới hạn Recovery:** tối đa 3 nhóm (`G1/G2/G3`), 2 cấu hình generation, `60` lượt dev (`<= 120` provider calls), `0` lần dùng lại câu hỏi trong 125+ journals đã khóa, không tự mở sprint tối ưu BM25 mới. *(Chu kỳ sửa lỗi sau `T7` + tập `post_t7_independent` & `post_t7_final` thực hiện theo phê duyệt tường minh `A1` ngày 30/11/2026 của owner).*
5. **Không tự mua tài nguyên**, không bịa Live URL, không tự xóa video local khi chưa có xác nhận tường minh từ owner.

### Final Public Release Receipt (Điền từ bằng chứng thực tế sau `T8`)

```text
Product: CampusAI — UET Admissions
Status: LIVE_PUBLIC_FREE_TIER (v1.0.0) — post_t7_final 6/6 PASS (100%); frozen T7 held-out40 4/6 NOT_MET preserved unmodified; public $0 HTTPS operational
Deployed Retrieval Profile: uet-lite-bm25 (BM25, 242 reviewed UET records, corpus uet-release-reviewed-source-candidate-20261129)
Frontend Host ($0) & Live URL: Vercel Hobby — https://uet-admissions.vercel.app (Previews Vercel Auth protected)
Backend Host ($0) & Readiness URL: Render Free (srv-dc6in35g1s2s73cn58tg) — https://campusai-uet-admissions-api.onrender.com/ready (HTTP 200; CAMPUSAI_STAGING_TOKEN removed; deploy dep-dc6ojq56e07s73ek6nqg, 36.3s, 0 OOM/errors)
Persistent QuotaStore ($0) & Restart/Live Telemetry: Upstash Redis Free (https://hardy-teal-229374.upstash.io) — strictly 2 keys (daily_quota_counter, circuit_breaker_state), 0 PII; restart preserved 5 -> 5 -> 6 and live T8 traffic persisted to admission:daily_count = 18, daily_attempts = 9, daily_tokens = 79766
Measured Host RAM / Cold Start / Warm Latency: CI Linux Lite container 41.32 MB peak RSS / 29.88 MB cgroup (46438171059 / 46355348459); Render Free 512MB/0.15CPU limit, deploy 36.3s / 16s boot / ~8s restart; warm /ready 361ms desktop / 400ms mobile (235.96ms staging p50); local post_t7_final retrieval p50=1ms p95=2ms, answered E2E p50=1.1385s p95=1.562s; live public smoke 0.503s–6.291s
Git SHA / uv.lock Hash / Docker Image Digest: base code 9b18296b826068f43e5e27e8adab2c98d0dcc437 (freeze tag uet-post-t7-final 17f1361d; Render deployed a0da516c; release tag v1.0.0) / 2f0592e21aa048112767145ae2b01b5171cc2d1d1b1b873e29e4dbd047766834 / sha256:ed1bc98731e9020440c0b6e31bc08ecc666b5e43ed693e0504e9c8f4861d62f
Corpus Snapshot / Model / Generation Mode: uet-release-reviewed-source-candidate-20261129 (f6a4aa2deb00b8946d5e5ab4058dc75c40c8dff5cada1bbc9e6b58566012b87d) / gemini-3.5-flash-lite / natural_grounded
Historical Held-out40 (Frozen uet-pre-heldout db720fb0, 40 q / 41 calls): Gate1 E2E 34/40 (85.00% NOT_MET); Gate2 R@5 33/35 (94.29% PASS); Gate3 CitPrec 40/40 & 0 err (100% PASS); Gate4 Coverage 31/35 (88.57% NOT_MET); Gate5 FR 1/35 (2.86% PASS); Gate6 CritMisinfo 0/40 (PASS) -> benchmarks/uet/results/final/report.md
Final Post-T7 Independent Validation (uet-post-t7-final 17f1361d, 24 q / 23 calls): Gate1 E2E 24/24 (100% PASS); Gate2 R@5 20/20 (100% PASS); Gate3 CitPrec 25/25 & 0 err (100% PASS); Gate4 Coverage 20/20 (100% PASS); Gate5 FR 0/20 (0% PASS); Gate6 CritMisinfo 0/24 (PASS) -> benchmarks/uet/results/post_t7_final/report.md
Total Questions vs Total Provider Calls: Dev Recovery 60/60 vs 53/120 calls; Held-out40 40/40 vs 41/80 calls; Post-T7 Round 1 40/40 vs 41 calls; Post-T7 Final 24/24 vs 23 calls; Public Smoke T8.2 6/6 (live Upstash daily_attempts=9 incl. prior checks)
Public Smoke n/N + Timestamp: 2026-11-30T14:42:06Z (Desktop 1440x900 + Mobile 390x844, 6 genuinely unasked turns): Turns 1,4,5,6 PASS (CN20, CN9 tuition, CN9 follow-up, 2028 absence; 200 OK citations); Turn 2 safe mismatch refusal (CN11 vs Thiet ke do hoa CN18); Turn 3 SAT 2026 HTTP 502 fail-closed validation edge block (no hallucination) -> docs/evidence/uet-public-smoke-20261130/smoke-summary.json
Public Security / CI / Container Checks: Live unauthenticated audit 9/9 PASS (200/404/403/413/400/429); CI uet-post-t7-final 6/6 PASS (46438171162) + docs CI 6/6 PASS (46440047456) + UET Lite actual runtime PASS (46438171059)
Free-Tier Quotas & Limitations: Strictly $0 (0 credit cards/billing): Gemini conservative 300 RPD/15 RPM cap, Render Free 512MB/0.15CPU spin-down after 15m idle, Upstash Free 500K cmd/mo (projected ~14.78%), Vercel Hobby 100GB BW; known Turn 3 SAT 2026 threshold 502 edge block; local MP4s (6 Readiness R + 5 held-out40 + 5 post_t7_independent + 3 post_t7_final + 2 public_smoke) retained pending explicit owner review
Rollback Reference: Tag uet-post-t7-final (17f1361d / code 9b18296b) · Tag uet-pre-heldout (db720fb0) · Readiness R 06981e2a
```

---

## 5. Nâng cấp Sau Phát hành (`P1–P4`) — Tối ưu Hội thoại, Hiệu năng, Thông lượng & UI (01/12/2026)

> **Lưu ý kiểm định:** Toàn bộ các hạng mục `P1–P4` bên dưới được triển khai và kiểm chứng sau mốc đóng băng `v1.0.0` (`T8`). Các kết quả lịch sử ở `held-out40` (`T7`), `post_t7_final` (`17f1361d`) và `Final Public Release Receipt` phía trên vẫn được giữ nguyên bất biến để đối chiếu.

#### `P1` — Hiểu Ngôn ngữ Tự nhiên, Định danh Cấu hình Đơn & Tra cứu Trực tiếp (`8ec06079`, `cff6b6f9`, `11b77184`)
* **File thao tác:** `configs/uet_bot_identity.json`, `src/campusai/deployment/config/bot_identity.py`, `src/campusai/rag/uet_intent.py`, `src/campusai/rag/uet_direct.py`, `src/campusai/rag/uet_answer.py`
* **Checklist thực thi:**
  - [x] **P1.1:** Router ngữ nghĩa TF-IDF + char 3/4-gram (`SemanticIntentRouter`) hỗ trợ tiếng Việt có/không dấu, viết tắt, lỗi gõ nhẹ, câu tiếng Anh, lời chào/cảm ơn/tạm biệt/`acknowledgment`/`vague_chat`, hỏi khả năng hỗ trợ và ngoài phạm vi.
  - [x] **P1.2:** Đọc thông tin tác giả (`Trương Bảo Kiên`, MSV `25020207`, lớp `K70I-IT4`, khoa FIT, VNU-UET) và thông báo dự án sinh viên độc lập (`affiliation`) từ đúng một nguồn cấu hình `configs/uet_bot_identity.json`, tách biệt hoàn toàn với đầu mối Phòng Đào tạo UET.
  - [x] **P1.3:** Tra cứu trực tiếp từ bản ghi xác minh (`try_direct_verified_answer`, `0` lượt gọi model AI) cho điểm chuẩn, học phí, ngưỡng đầu vào, danh mục ngành/chỉ tiêu, thông tin liên hệ, lịch thi HSA 2027 dự kiến và khung tham khảo không cam kết đỗ/trượt.

#### `P2` — Hội thoại Nhiều lượt, So sánh, Đính chính & Tách Câu Nhiều ý (`11b77184`)
* **File thao tác:** `src/campusai/retrieval/uet.py`, `src/campusai/rag/uet_evidence.py`, `src/campusai/rag/uet_direct.py`, `src/campusai/rag/uet_answer.py`, `tests/test_uet_optimization.py`
* **Checklist thực thi:**
  - [x] **P2.1:** Hỗ trợ so sánh nhiều năm (`2026 và 2025`, `2027 và 2026`) và nhiều ngành (`CNTT và Khoa học máy tính`) bằng số học `Decimal` chính xác từ bản ghi gốc, ưu tiên năm nêu trong câu hỏi hơn bộ chọn `#year`, xử lý khuyết năm `2027` trung thực và vẫn giữ hợp đồng `clarification` khi thiếu ngành.
  - [x] **P2.2:** Đính chính giữa phiên (`lộn, ý em là Khoa học máy tính, vẫn hai năm đó`) và tiếp nối làm rõ 1–2 từ (`CNTT`) ngay cả sau lượt thiếu một phần (ví dụ cặp điểm chuẩn + học phí).
  - [x] **P2.3:** Tách câu nhiều ý & đa nguồn (`_split_mixed_clauses`, truy xuất từng chủ đề/năm độc lập và tổng hợp trực tiếp): xử lý trọn vẹn `tác giả + hotline`, `ngoài phạm vi (thời tiết) + hạn nộp minh chứng`, `HSA 2027 dự kiến + điểm chuẩn 2026 chính thức`, `minh chứng trực tuyến Studenthub + cổng ĐKXT + hotline`, và `4 phương thức + IELTS 6.5 + giới hạn công bố HSA 105`.

#### `P3` — Tối ưu Thông lượng, Cache Phiên bản Nguồn & Bền vững Trạng thái Lỗi (`8ec06079`, `11b77184`)
* **File thao tác:** `src/campusai/uet_web.py`, `src/campusai/deployment/uet_admission.py`, `src/campusai/deployment/uet_ingress.py`, `scripts/operations/uet_public.py`, `scripts/operations/serve_uet_public.py`, `src/campusai/ui/scripts/admissions.js`, `tests/test_uet_public_admission.py`
* **Checklist thực thi:**
  - [x] **P3.1:** Cache trả lời SHA-256 theo hash phiên bản chỉ mục (`_VersionedAnswerCache`) và fallback an toàn bằng trích đoạn đã kiểm chứng khi model quá tải/chạm hạn mức (`build_provider_fallback`).
  - [x] **P3.2:** Tách luồng zero-LLM fast path (`try_zero_cost_query` + `_FastPathRateLimiter` `60 req/phút/client`) không trừ ngân sách AI `300/ngày` và Upstash KV; nâng trần AI `DurableQueryAdmission` lên `12` mặc định (`15` tối đa) `req/phút/client` và `15 req/phút` toàn cục khớp Gemini Free Tier (`15 RPM`). Xác minh thực tế Chrome `22` lượt liên tiếp trong ~10s qua `public_uet_ingress` đạt `0` lỗi `429`/`502`, chỉ tiêu thụ `2` lượt Gemini.
  - [x] **P3.3:** Giữ câu hỏi & ngữ cảnh khi lỗi, nút `Thử lại` tại chỗ không nhân đôi tin nhắn, chặn gửi trùng/`Dừng chờ`/`Cuộc trò chuyện mới` loại bỏ phản hồi muộn, và bền vững đếm ngược `retryReadyAt` trong `sessionStorage` khi reload trang giữa chừng.

#### `P4` — Giao diện Thu gọn Nguồn tham khảo & Trình bày Dễ đọc (`c6db6f94`)
* **File thao tác:** `src/campusai/ui/scripts/admissions.js`, `src/campusai/ui/styles/admissions.css`, `src/campusai/ui/pages/admissions.html`, `src/campusai/rag/uet_direct.py`, `src/campusai/rag/uet_intent.py`
* **Checklist thực thi:**
  - [x] **P4.1:** Bọc danh sách trích dẫn trong `<details class="sources-drawer">` đóng mặc định (`› Nguồn tham khảo (N)`), bấm để xổ/thu hoặc bấm chip `[1]`/`[2]` trong câu trả lời để tự mở và cuộn tới thẻ nguồn; giữ nguyên `Xem đoạn trích` và sao chép đủ link trang PDF.
  - [x] **P4.2:** Trình bày câu trả lời trong thẻ sáng với DOM thuần an toàn XSS (`renderFormattedAnswer`: chữ đậm, danh sách `<ul>/<li>`, liên kết UET an toàn, chip trích dẫn) và định dạng rõ danh mục minh chứng `TT: 1..4` / liên hệ Phòng Đào tạo.
  - [x] **P4.3 — Kiểm chứng Production Live (`c6db6f94`):** `80` UET focused tests & `check_uet_ui.py` **`47/47 PASS`** tại `c6db6f94` (full offline test suite **`3,747 passed, 1 skipped`** & `replay_uet_g3` **`PASS`** tại `11b77184`), `secret_scan` & `git diff --check` sạch; kiểm tra trực tiếp desktop & mobile (`390x844`) trên `https://uet-admissions.vercel.app/` đạt `HTTP 200`, `0` lỗi console JS, video & ảnh chụp lưu local ngoài Git.

---

## 6. Post-Launch Self-Test & Generalizable Quality/UX Fixes (`2026-12-01`)

> **Verification boundary:** Historical `T7` (`held-out40`), `T8` (`post_t7_final`), and `Final Public Release Receipt` records remain immutable. All new test prompts in this cycle passed `scripts.release.browser_question_locks.check_new_questions` (`0` collisions against `question_lock_registry` and `159` retained attempt journals). Author and affiliation strings continue to be loaded exclusively from `configs/uet_bot_identity.json` via `src/campusai/deployment/config/bot_identity.py`.

### 6.1. Baseline Self-Test Discovery (`44` Cases / `49` Prompts)
- **Live Render + Vercel + Local Ingress Baseline:** `21 PASS`, `10 WARN`, `13 FAIL` (`0` lock collisions).
- **Root Causes Identified:**
  1. **Programme Code Collisions & Typo Gaps (`uet_intent.py`, `retrieval/uet.py`):** `extract_corpus_programmes` selected longest historical strings across 2020–2026 (`CN3 -> Kỹ thuật năng lượng`, `CN8 -> Mạng máy tính...`) and injected stale fallback `CN16`; fuzzy matching alongside explicit codes was missing.
  2. **Intent, Language & Affiliation Precision (`uet_intent.py`):** Standalone `\bcan\b` and single-token collisions broke `is_english_query`; broad campus/count queries misrouted to `scholarships`; `"chính thức"` triggered false `affiliation` disclaimers on exam/plan queries without portal/bot referents; polite openers masked `outside_scope` in mixed clauses; `"tsa"` appeared in `methods` prototypes; pure self-correction follow-ups risked overwriting inherited topic.
  3. **Retrieval & Direct-Lookup Coverage (`retrieval/uet.py`, `uet_direct.py`):** Strict code filters blocked partial-list Decree 179 `scholarships` (`CN18`) and broad+specific `tuition`/`programmes` queries; `"mã trường"` missed `"Mã cơ sở đào tạo trong tuyển sinh: QHI"`; SAT/HSA + `entry_threshold` (`24`/`22`), IELTS decimal bands (`IELTS Academic 6.5`/`7.5`), and HSG `tuyển thẳng` + bonus + mandatory conditions lacked generalizable retrieval boosts and deterministic formatting.
  4. **Validator & Web Disambiguation (`uet_grounded.py`, `uet_web.py`):** Rigid `uet_grounded.py` checks rejected uncited pure missing-evidence disclosures, English `"<year> <noun>"` phrases, and digit-count descriptors (`7 số` / `7-digit`); `"quy đổi sang"` and `"xét tuyển bằng điểm thi"` triggered false clarifications; unsupported external exams (`TSA`/`ACT`) lacked a dynamic `bm25.items` abstention check.
  5. **Ingress 4xx Quota Leak & UI Polish (`uet_ingress.py`, `uet_web.py`, `src/campusai/ui/*`):** Invalid `400`/`415`/`413` requests consumed `DurableQueryAdmission` AI quota rows before validation; UI had `.cite-chip` trailing punctuation spacing, duplicated `" / "` citation titles, missing safe DOM rendering for Markdown headings/ordered lists/tables, and dangling prefix tiles (`"Học phí ngành "`, `"Điểm chuẩn ngành "`).

### 6.2. Generalizable Fixes & Verified Post-Fix Results
- **Modified Modules (Final):** `src/campusai/rag/uet_intent.py`, `src/campusai/rag/uet_evidence.py`, `src/campusai/rag/uet_answer.py`, `src/campusai/retrieval/uet.py`, `src/campusai/rag/uet_direct.py`, `src/campusai/rag/uet_grounded.py`, `src/campusai/uet_web.py`, `src/campusai/deployment/uet_ingress.py`, `src/campusai/ui/pages/admissions.html`, `src/campusai/ui/scripts/admissions.js`, `src/campusai/ui/styles/admissions.css`, `README.md`, `docs/assets/campusai-live-qa-demo.gif`, and new regression suite `tests/test_uet_m2_fixes.py`.
- **Owner Pre-existing Local Files Preserved Untouched:** `src/campusai/retrieval/identity_anchors.py` (pre-existing `M`), `campusai_uet_admissions_master_plan_v3_3.md` (pre-existing `??`), and `tests/test_identity_vocabulary_cache.py` (pre-existing `??`).
- **Verification Status (Final Post-Upgrade Build, `configs/key.yaml` real Gemini + offline suites):**
  - [x] **Universal Off-Domain / Chitchat Handling & Direct Lookup Hardening:** Mọi lượt nhập bất kỳ (ngoài phạm vi như lập trình/toán/ẩm thực/ký túc xá/hệ vừa học vừa làm hoặc câu vu vơ) đều được phản hồi rõ ràng rằng dữ liệu/domain chỉ phục vụ **tuyển sinh đại học chính quy VNU-UET** với `0` lượt LLM; sửa triệt để lỗi `"năm nay"` (`CN19`), tách dấu phẩy số thập phân (`26,8`) trong `_split_mixed_clauses`, tách quy định HSG cấp tỉnh/ĐHQGHN (`7.2 b`, `+1,5`/`+1,0`/`+0,5`, học lực 3 năm tốt/giỏi) khỏi tuyển thẳng quốc gia (`7.1`), nhận diện `"nguồn tuyển"` -> `methods` (`2.1`), `"Mã trường"` -> `QHI`, `"15 nguyện vọng + dkytuyensinh"`, `Studenthub` minh chứng `TT: 1..4`, `"2026-2027 annual tuition"`, IELTS online / `6.5`, dự đoán `A00 CN11`, và chặn `may(?!\s+tinh\b)` + generic modifiers (`language`/`health`/`entrance`/`A-Level`).
  - [x] **Post-Upgrade `40`-Turn Real-Inference Evaluation (`evaluation/post_upgrade_40_20261201/`):** Bộ 40 câu hoàn toàn mới phân bổ chuẩn 7 nhóm (`programmes: 7`, `methods: 8`, `scores: 7`, `tuition_scholarships: 5`, `procedures: 5`, `followup: 3`, `absence: 5`, **`0` trùng lặp câu đã khóa**) chạy qua WSGI + `gemini-3.5-flash-lite` đạt **cả `6/6` Acceptance Gates `>= 95%`**: End-to-End Accuracy **`40/40 (100.00%)`**, Recall@5 **`35/35 (100.00%)`**, Citation Precision **`50/50 (100.00%, 0 hard err)`**, Cited Coverage **`35/35 (100.00%)`**, False Rejection **`0/35 (0.00%)`**, Critical Misinformation **`0/40 (0)`** (`2` lượt LLM thật, `p50 = 85.5 ms`, `p95 = 843 ms`, `max = 1.961s`). *(Các số liệu lịch sử đóng băng ở `T7.3 held-out40` được giữ nguyên bất biến theo `AGENTS.md`).*
  - [x] **Offline Regression, Lock & Build Verification:** Full repository pytest suite (`pytest -q tests`), focused UET suites (`tests/test_uet_m2_fixes.py` với `157` chuỗi AST `all_genuinely_unasked: true`, `0` collisions), `check_uet_ui.py` **`47/47 PASS`**, `build_uet_frontend.mjs`, `node --check admissions.js`, `replay_uet_g3` **`PASS`**, `secret_scan` **`PASS`**, và `git diff --check` sạch.
  - [x] **`README.md` Portfolio Rewrite & Real Q&A Video Demo:** Trình bày lại [README.md](README.md) chuyên nghiệp cho HR/Tech Reviewer kèm biểu đồ Mermaid, bảng tiến hóa benchmark 3 mốc (`held-out40` -> `post_t7_final` -> `post_upgrade_40`), và ảnh động thực tế [campusai-live-qa-demo.gif](docs/assets/campusai-live-qa-demo.gif) kết xuất từ phiên quay Chrome thật (`evaluation/demo_20261201/session/videos/web-session.mp4`, giữ local ngoài Git chờ owner xem trước khi xóa).
  - [x] **Iteration 2–6 Adversarial Hardening (`uet_web.py`, `uet_grounded.py`, `uet_intent.py`, `uet_direct.py`, `retrieval/uet.py`):**
    - Cutoff/comparison/trend range preservation (`YYYY-YYYY` rewritten to `academic year YYYY-YYYY` only on academic-year metrics without comparison/trend/increase/decrease/cutoff/threshold/quota cues so `2025-2026` retains both `[2025, 2026]`).
    - Syntactic `_unsupported_exam_response` (no false positives on `AD`/`GPA`/`DS`/open `"điểm thi nào"`/`"which exam"`/`"direct admission"`/`"international certificates"`/`"online applications"`/`"original transcripts"`/`"electronic transcripts"`/`"conditional admission"`/`"independent applicants"`/`"bachelor degrees"`/`"second degrees"` nor generic document/test phrases `"language tests"`, `"health certificates"`, `"entrance exams"`; whitespace + `\b` lookahead boundaries prevent mid-word/prefix backtracking; `a(?!-)` preserves hyphenated `A-Level`; catches `GRE`, `ACT`, `PTE`, `Duolingo`, `AP`, `IB`, `V-SAT`, `TOPIK`, `GMAT`, `A-Level`; normalizes `"nhận điểm thi ..."` / `"xét tuyển điểm thi ..."` without cutoff cues to `methods`).
    - `_reconcile_citation_year` (`C-04` `year: 2026`), synced `_CONDITION`/`_RULE_ASSERTION_RE` parity & contrast/causal/`thì` splitting in `uet_grounded.py`, smart-punctuation-safe `is_english_query` (supporting uncoded computer majors via `may(?!\s+tinh\b)`), portal-referent `affiliation` w/ year, OOS split handling, dynamic Decree extraction, and `L-API-01` (`0` quota rows consumed on `4xx`).

---

## 7. Nâng cấp Trải nghiệm Hội thoại, Ngữ cảnh, Giao diện & Hình ảnh Trực quan (2026-12-01)

* **Phạm vi nâng cấp:** Không đổi hợp đồng `T7/T8` hay cấu hình production (không tự ý deploy production); giữ nguyên 3 file pre-existing local của owner chưa commit.
* **Hạng mục đã hoàn thành & kiểm chứng:**
  - [x] **NLU & Giao tiếp Tự nhiên Giống ChatGPT (`src/campusai/rag/uet_intent.py`, `src/campusai/rag/uet_answer.py`, `src/campusai/rag/uet_evidence.py`, `src/campusai/rag/uet_direct.py`):** Phân biệt `banter` (chào hỏi tiếng lóng, khen ngợi, trêu chọc, đùa vui, đồng cảm stress ôn thi, trò chuyện đời thường) với `campus_explore` (khám phá khuôn viên Xuân Thủy/Hòa Lạc, CLB, phòng thí nghiệm, khoa/viện, KTX Mỹ Đình) và `outside_scope` thực tế (không bịa đặt số liệu ngoài phạm vi); hỗ trợ hồi đáp LLM thân thiện qua `GeminiClient.complete(...)` kèm fallback offline `_FailLLM`.
  - [x] **Trí nhớ Hội thoại Xuyên suốt Đa lượt (`src/campusai/ui/scripts/admissions.js`, `src/campusai/rag/uet_evidence.py`, `src/campusai/uet_web.py`):** Lưu tới `8` lượt `user` + `assistant` (bao gồm cả các lượt đùa vui/khám phá), giữ ổn định referent tuyển sinh qua tối đa `2` lượt tuyển sinh gần nhất mà không bị xóa khi xen giữa các câu đùa hoặc chuyển chủ đề; cache `_VersionedAnswerCache` nhận diện ngữ cảnh hội thoại và chặn cắt ngang multi-intent comparison + IELTS/methods.
  - [x] **Tích hợp Hình ảnh Thực tế Xác minh & Giao diện Lightbox/Carousel (`scripts/operations/build_uet_media_catalog.py`, `configs/uet_media_catalog.json`, `configs/uet_campus_overview.json`, `src/campusai/rag/uet_media.py`, `src/campusai/http_transport.py`, `scripts/release/build_uet_frontend.mjs`, `src/campusai/ui/*`):** Thu thập và kiểm chứng live HTTPS (`HTTP 200`, `image/*`, giải mã OpenCV `>= 480x280`, lọc logo/banner/trùng lặp biến thể WP) được `79` ảnh thực tế và `29` bài viết tổng quan chính thức từ VNU-UET; cập nhật CSP `img-src` & allowlist; trình bày ảnh đơn / lưới / carousel + zoom Lightbox toàn màn hình có caption, link nguồn gốc và bàn phím `Escape`/Prev/Next, trả về văn bản đầy đủ khi không có ảnh xác minh (ví dụ KTX Mỹ Đình), hỗ trợ Markdown `* ` bullet, `> ` blockquote, `*italic*` và composer responsive mobile.
  - [x] **Kiểm thử & Nghiệm thu (`tests/test_uet_conversational_and_media.py`, `scripts/evaluation/live_20turn_chat_eval.py`):** Kiểm chứng offline toàn repo + `47/47` `check_uet_ui.py` + `build_uet_frontend.mjs` + `replay_uet_g3` + `22` lượt hội thoại liên tục trên Chrome thật với Gemini `gemini-3.5-flash-lite` (`0` trùng câu hỏi đã khóa, quay video MP4 cục bộ ngoài Git tại `evaluation/results/live_upgrade_22turn_*/videos/`).

---

## 8. Nâng cấp Semantic LLM-First NLU, Ảnh Chủ động theo Ngữ cảnh & Tối ưu Trình bày (2026-12-01)

* **Phạm vi nâng cấp:** Không thay đổi cấu hình production hoặc tự động deploy; giữ nguyên tính toàn vẹn trích dẫn `[1]` và các file local pre-existing của owner.
* **Hạng mục đã hoàn thành & kiểm chứng:**
  - [x] **Semantic LLM-First Turn Planner (`src/campusai/rag/uet_nlu.py`, `src/campusai/rag/uet_answer.py`):** Bổ sung `understand_turn_with_llm` theo schema `_NLU_SCHEMA` đọc tới `8` lượt hội thoại gần nhất để hiểu ngữ nghĩa, hàm ý, mỉa mai, đùa vui, khen ngợi/trêu chọc, đính chính sau nhầm lẫn, lo lắng tâm lý, tiếng Việt không dấu/lóng/tiếng Anh và đa ý định kết hợp trong 1 câu (`banter | admissions | explore | mixed | clarify | outside_factual`). Hợp nhất kết quả qua `_merge_planned_response` với citation renumbering toàn cục, chuẩn hóa bridge không chứa citation/URL giả, và `has_bridge` trong `_campus_explore_reply` chống lặp lời chào từ lượt trước. Giữ zero-LLM fast-path cho lời chào/cảm ơn tối giản và tra cứu bảng biểu khô ngắn (`should_skip_nlu_fast_path`), sửa lỗi double-retrieval trên đường dẫn tắt và thắt chặt `_AUTHOR_CUE_RE` trong `uet_intent.py` để câu tán gẫu gọi `"bot"` không bị nhận nhầm sang câu hỏi tác giả.
  - [x] **Ảnh Chủ động & Tổng quan Ngành/Khoa (`src/campusai/rag/uet_media.py`):** Tự động gắn `visual_categories` (`faculty_*`, `labs_research`, `clubs_events`, `career_events`, `campus_*`) khi người dùng tìm hiểu ngành/khoa/môi trường học/cơ hội việc làm (ví dụ `CN14`, `CN17`, `CN7`, chip bán dẫn, Job Fair) **ngay cả khi không yêu cầu xem ảnh trực tiếp**, bổ sung `_PROGRAMME_VISUAL_FALLBACK` và giữ biên trung thực `0` ảnh giả cho KTX Mỹ Đình. Kiểm chứng `79/79` URL ảnh trong catalog trả `HTTP < 400`.
  - [x] **Độ Bóng Giao diện (`src/campusai/ui/styles/admissions.css`):** Tinh chỉnh đổ bóng thẻ trả lời, zebra striping + hover hàng cho `.answer-table` và viền/hiệu ứng hover cho `.media-card`.
  - [x] **Mở rộng Dữ liệu Lãnh đạo, Giảng viên, Phòng Thí nghiệm & Trả lời Đúng Trọng tâm (`build_uet_media_catalog.py`, `uet_media.py`, `uet_direct.py`, `uet_intent.py`, `uet_nlu.py`, `uet_answer.py`):**
    * Thu thập xác thực từ nguồn chính thức (`uet.vnu.edu.vn/ban-giam-hieu/`, `hoi-dong-truong/`, `co-cau-to-chuc/`, `nha-giao-nhan-dan-nha-giao-uu-tu/`, `vien-tri-tue-nhan-tao/`, `phong-thi-nghie%cc%a3m-cn-nano/`, `trung-tam-nghien-cuu-die%cc%a3n-tu%cc%89-vie%cc%83n-thong/`, `www.fit.uet.vnu.edu.vn/giang-vien/`, `cac-bo-mon-va-phong-thi-nghiem/`, `fet.uet.vnu.edu.vn/...`), nâng tổng số bài tổng quan xác thực từ `29` lên **`39`** (đồng bộ cả `configs/` và `src/campusai/rag/data/`).
    * Thêm `_try_format_metric_extrema` (tính chính xác min/max và mọi trường hợp đồng hạng bằng `Decimal`, ví dụ chỉ tiêu 2026 thấp nhất `60`: `CN4/CN10/CN13/CN21`, cao nhất `480`: `CN9`) và `_try_format_filtered_programmes` (lọc ngành theo chủ đề như *"có ngành nào về sinh học không"* -> trả trực tiếp `CN21` hoặc trả *"Không"* trung thực khi ngành không có trong danh mục thay vì liệt kê cả 20 ngành).
    * Sửa lỗi `_AFFILIATION_SUBJECT_RE` (`cong\s+thong\s+tin` thay vì `\bcong\b` trong *"Công nghệ"* + loại trừ xung đột `_CAMPUS_EXPLORE_RE`) giúp câu hỏi về Hiệu trưởng/Ban Giám hiệu (`GS.TS. Chử Đức Trình`, `TS. Nguyễn Thu Hương`, `PGS.TS. Nguyễn Hoài Sơn`), Nhà giáo Nhân dân/Ưu tú, đội ngũ giảng viên và tên các phòng thí nghiệm cụ thể trả lời trực diện có trích dẫn `[1]`.
  - [x] **Màn hình chờ Khởi động Thông minh (`admissions.html`, `admissions.css`, `admissions.js`):** Hiển thị logo `CampusAI` ở chính giữa màn hình với hiệu ứng vệt sáng, vòng hào quang và các tia lấp lánh (`#startup-splash`, `@keyframes brandShimmer`, `@keyframes twinkleSpark`, hỗ trợ `prefers-reduced-motion`) trong lúc `/ready` đánh thức máy chủ và nạp chỉ mục (`AbortController` 10s, poll nhanh `2.5s`, hiển thị bộ đếm giây & nút `Thử kết nối lại` nếu lỗi); tự động mở vào giao diện chat và focus sẵn `#question` ngay khi backend sẵn sàng để người dùng có thể hỏi ngay lập tức.
  - [x] **Kiểm chứng Offline & Live `22` Lượt Chưa Từng Thấy (`tests/test_uet_conversational_and_media.py`, `scripts/evaluation/live_20turn_chat_eval.py --scenario unseen_v2`):** Thực nghiệm Chrome thật (`1440x900` & `390x844`) + Gemini `gemini-3.5-flash-lite` với `22` câu mới (`0` trùng question lock registry, `31` Gemini HTTP calls, `2` zero-LLM turns `U05/U19`, `8` visual turns tải ảnh thật thành công kèm zoom Lightbox, `0` lỗi JS console, `0` tràn ngang desktop/mobile); ghi nhận lượt `U09` (~`25 điểm`) bị validator chặn an toàn `HTTP 502` trong đợt chạy 22 lượt, sau đó đã sửa triệt để ở `uet_direct.py`, `uet_grounded.py`, `uet_answer.py` (tra cứu bảng điểm chuẩn gần mức điểm người dùng có `[1]` + whitelist ngữ cảnh so sánh điểm thi thử trong validator), đổi `img.loading = "eager"` ở `admissions.js` (`5/5` ảnh carousel nạp sẵn trước khi cuộn) và chống ngắt dòng cột mã ngành (`white-space:nowrap`) ở `admissions.css`; kiểm chứng lại live trên Chrome + Gemini với câu hỏi mới (`25,5 điểm` trả bảng `HTTP 200`, carousel `5/5` loaded) và `check_uet_ui.py` **`47/47 PASS`**. Video MP4 cục bộ ngoài Git tại `evaluation/results/live_unseen_semantic_20261201/videos/` chờ owner xem trước khi xóa.

---

## 9. Nâng cấp Toàn diện Kiến trúc RAG, Bộ lọc Thời gian Động, Đa ý định Song song & Trạng thái Frontend (2026-12-02)

* **Phạm vi:** Sửa tại tầng kiến trúc tổng quát (không hardcode câu hỏi/câu trả lời, không tự ý deploy production); giữ nguyên 3 file local pre-existing của owner và toàn bộ dữ liệu/kết quả đóng băng lịch sử (`T7 held-out40`, `post_t7_final`).
* **Hạng mục đã hoàn thành & kiểm chứng:**
  - [x] **Dynamic Temporal Filter (`src/campusai/rag/uet_evidence.py`, `src/campusai/rag/uet_direct.py`, `src/campusai/rag/uet_answer.py`):** Thêm `latest_official_year(items)` và `_available_official_years(items)` (xóa hardcode `2026`/`2027`), mở rộng khoảng năm rõ ràng (`từ 2022 đến 2025`, `giai đoạn ...`, `từ 2023 đến nay`), mặc định 3 năm chính thức gần nhất cho câu hỏi xu hướng không nêu năm (`qua các năm gần đây`), hỗ trợ bảng tổng hợp Markdown 3+ năm (kể cả mốc đa phương thức 2022), giữ nguyên hợp đồng `_requested_years()` trong unit tests và phát hiện + công khai xung đột với `#year` thủ công qua `year_conflict`, `temporal_mode`, `year_status`, `effective_years`.
  - [x] **Multi-Intent Parallel Decomposition & Adaptive Overview Coverage (`src/campusai/rag/uet_nlu.py`, `src/campusai/rag/uet_answer.py`, `src/campusai/retrieval/uet.py`):** Thêm `admissions_sub_queries` & `temporal_mode` vào `_NLU_SCHEMA`, thực thi song song có chặn (`ThreadPoolExecutor(max_workers=3)`, shared 24s deadline) kèm cô lập lỗi từng nhánh (`sub_query_coverage`) để một nhánh thiếu nguồn hoặc lỗi không làm hỏng các nhánh còn lại; tăng `top_k` cho câu hỏi tổng quan và boost RRF bảng biểu/tổng hợp; siết prompt `natural_grounded` chống lặp nội dung lịch sử và cấm NLU gắn `outside_factual` toàn cục cho câu trộn lẫn thông tin đại học chính quy VNU-UET với bậc học/trường khác.
  - [x] **Frontend State Machine, `postProcessResponse`, Markdown/LaTeX DOM & Dynamic Badges (`src/campusai/ui/scripts/admissions.js`, `src/campusai/ui/styles/admissions.css`):** Chuẩn hóa máy trạng thái `REQUEST_STATES` (`idle | loading | retrying | success | error | aborted`) với `AbortController`, monotonic `requestSeq`, `MAX_MANUAL_RETRIES = 3`, bảo toàn bối cảnh khi `Thử lại`, cô lập phản hồi muộn khi `Dừng chờ` / `Cuộc trò chuyện mới`; thêm `postProcessResponse` (chuẩn hóa khoảng trắng, đơn vị `m²/m³/km²/°C`, dấu câu trích dẫn `[1]` mà không làm hỏng code block/URL/LaTeX); render Markdown code block (`` ``` ``), liên kết nội tuyến kiểm định, công thức toán LaTeX `$$...$$`, `\[...\]`, `$...$`, `\(...\)` bằng DOM thuần an toàn XSS/CSP; hiển thị badge năm/trạng thái động và pill cảnh báo xung đột bộ lọc `.answer-year-conflict` (chỉ gắn badge năm khi `status === "answered"`).
  - [x] **Kiểm chứng Before/After & Live `22` Lượt (`tests/test_uet_conversational_and_media.py`, `scripts/evaluation/live_20turn_chat_eval.py --scenario unseen_v3`):**
    * Thực nghiệm Chrome thật (`1440x900` & `390x844`) + `gemini-3.5-flash-lite` trên `22` câu mới chưa từng khóa (`all_genuinely_unasked: True`): `22/22 HTTP 200`, `0` lỗi JS console, `0` tràn ngang desktop/mobile, `27` lượt gọi Gemini (giảm so với `31` của baseline `unseen_v2`), `p50 = 1610.4ms` (giảm từ `2921.0ms`), `p95 = 3360.5ms` (giảm từ `9606.6ms`), `4/4` lượt hình ảnh thực tế tải thành công + Lightbox. Ghi nhận `3` lỗi biên từ phiên live (`**` dư trong nhãn bảng 2022/extrema, câu phủ định rời rạc `Kiến trúc hay Dược học`, NLU trộn `tiến sĩ` trong `V18`, và badge `2028 · Chính thức` trên thông báo `V21`), sau đó đã sửa triệt để ở `uet_direct.py`, `uet_evidence.py`, `uet_nlu.py`, `admissions.js`, xác minh lại bằng `pytest`, Chrome DOM render (`hasMathInline=true`, `hasMathBlock=true`, `hasCode=true`, `badgeOk="Giai đoạn: 2022–2025 · Lịch sử"`, `badgeEmptyOnFail=""`), `check_uet_ui.py` **`47/47 PASS`** và `build_uet_frontend.mjs`. Video phiên live `evaluation/results/live_unseen_v3_20261202/videos/web-session.mp4` được lưu local ngoài Git chờ owner xem trước khi xóa.

---

## 10. Nâng cấp Intent-First NLU, Chiến lược Phản hồi Phổ thông & Giao diện Trung tính (2026-12-02)

* **Nguyên nhân gốc rễ đã xử lý:**
  1. `_NoLLMProbe()` + `should_skip_nlu_fast_path` & `_FOLLOWUP_CONTINUATION_RE` (`\bcon\b` trùng `"con chó"`/`"con mèo"`, `"có mấy"` trùng `cutoff` TF-IDF) từng chặn các câu hỏi phổ thông/ngắn trước khi tới LLM NLU, khiến chatbot trả lời lệch sang gợi ý tuyển sinh (`_vague_clarify_prompt`) hoặc từ chối domain (`outside_scope`).
  2. Thiếu chiến lược riêng cho **kiến thức phổ thông/phép tính/khái niệm** (`general_knowledge`), **từ chối tác vụ ngoài phạm vi** (`task_refusal`: phân biệt *"HTTP là gì"* vs *"code hộ trang HTML"* / *"tạo ảnh"*), và **điều chỉnh văn phong/độ dài** (`style_adjust`: *"nói ngắn gọn lại"*); thiếu giải nghĩa năm tương đối `"năm ngoái"` (`base_year - 1`) trong `uet_evidence.py`; và `_campus_explore_reply` từng liệt kê toàn bộ bài overview Ban Giám hiệu + 100 Giảng viên FIT khi người dùng chỉ hỏi Hiệu trưởng.
  3. CSS `.answer.notice>p:first-of-type` tô nền vàng (`#FEF3C7`) cho mọi phản hồi ngoài phạm vi, từ chối tác vụ, làm rõ hoặc thiếu nguồn.
* **Hạng mục đã hoàn thành & kiểm chứng:**
  - [x] **Intent-First Pipeline (`uet_nlu.py`, `uet_intent.py`, `uet_answer.py`, `uet_evidence.py`, `uet_direct.py`):** Bổ sung `general_knowledge`, `task_refusal`, `style_adjust` + tự kiểm tra nội bộ im lặng trong `understand_turn_with_llm`; giới hạn `should_skip_nlu_fast_path` chỉ bỏ qua LLM cho greeting tối giản và tra cứu UET có tín hiệu domain tường minh (`_EXPLICIT_UET_FAST_SIGNAL_RE`); sửa `\bcon\b` tiếp nối đòi hỏi ngữ cảnh hợp lệ; giải nghĩa `"năm ngoái"` -> `base_year - 1` (`2026 -> 2025`); giữ nguyên mức điểm thí sinh (`27,5` / `28,5 điểm`) qua score-band fallback; và lọc trọng tâm `rector_only` cho câu hỏi Hiệu trưởng (`GS. TS. Chử Đức Trình [1]`).
  - [x] **Giao diện Phản hồi Trung tính (`admissions.css`, `admissions.js`):** Bỏ nền vàng cảnh báo khỏi `.answer.notice`, chỉ giữ nhấn màu cảnh báo hệ thống thật cho `.answer.system-warning` (`degraded_fallback`) và đỏ cho `.answer.error`.
  - [x] **Kiểm chứng Live Chrome + Gemini (`intent_first`, `intent_first_v2`, `intent_first_v3`, `pivot_domain`) & Offline:** Sau các bản vá cuối, `intent_first_v3` đạt **`6/6 PASS`** (`100%`, `0` browser exceptions, `0` tràn ngang, `first_p_bg="rgba(0,0,0,0)"` không tô vàng): trả lời đúng `"Mèo thường có 4 chân."`, `"Con nhện thường có 8 chân."`, `"Nước tinh khiết sôi ở 100°C..."`, bảng tham khảo `28,5 điểm` UET có `[1]`, từ chối lịch sự tác vụ viết HTML/CSS bán hàng và giải thích trực tiếp `"HTML là viết tắt của..."`; `pivot_domain` đạt **`4/4 PASS`** kiểm chứng từ chối yêu cầu vô lý/bên lề (vay 500 tỷ mua tên lửa, viết văn 2000 chữ, kiến thức phổ thông) và bẻ lái khéo léo về tư vấn tuyển sinh VNU-UET; kết hợp `IV01..IV12` (`"15 cộng 27 bằng 42."`, `"Hiệu trưởng... GS. TS. Chử Đức Trình [1]"`, `"nhà mình kinh tế eo hẹp..."` -> học phí + học bổng, `"nói tóm tắt ngắn gọn..."`, `"còn năm ngoái..."` -> `CN8 2025: 27.86 [1]`). Video ghi hình các phiên kiểm thử lưu local ngoài Git tại `evaluation/results/live_*_20261202/videos/`.

---

## 11. Khắc phục Triệt để 6 Nhóm Lỗi Kiến trúc RAG, NLU/Routing & UI/UX (2026-12-02)

* **Nguyên nhân gốc rễ & Sửa lỗi Tổng quát (Zero Hardcoding):**
  1. **Cô lập Ngữ cảnh Đa lượt (`uet_nlu.py`, `uet_answer.py`, `uet_media.py`):** Bổ sung `is_followup` trong `_NLU_SCHEMA`, hạ `temperature` NLU (`0.35 -> 0.15`), chỉ truyền lịch sử ngắn khi thực sự là câu nối tiếp/rút gọn (`is_followup`), cô lập hoàn toàn truy xuất `admissions_sub_queries`, `answer_uet`, `retrieve_uet_media` và `search_campus_overview` khỏi lịch sử các chủ đề cũ.
  2. **Chống Lặp Fallback 2 lần (`uet_answer.py`):** Không đếm kết quả `policy_reason == "vague_clarify"` vào `answered_count` trong `_execute_sub_queries_parallel`, phát sinh một thông báo thiếu nguồn hợp nhất khi các nhánh con đều thiếu dữ liệu, và bổ sung `_dedupe_response_blocks` khử đoạn trùng ở đầu ra.
  3. **Entity & Intent Routing (`uet_web.py`, `uet_intent.py`):** Loại trừ từ tiếng Việt có dấu Unicode trong `_unsupported_exam_response` để `"cãi"`/`"cái"`/`"bài"` không bị bỏ dấu nhầm thành chứng chỉ `CAI` (vẫn giữ viết hoa đúng chuẩn cho `V-SAT`, `GRE`, `PTE`, `CAI`); thắt chặt `_PORTAL_BOT_REFERENT_RE` + `_DATA_ANNOUNCEMENT_REFERENT_RE` để `"số liệu chính thức"` không kích hoạt nhầm `affiliation` trong khi vẫn nhận diện đúng câu hỏi về trang/chatbot chính thức.
  4. **Bảo toàn Grounding trên `style_adjust` & Giới hạn Payload (`uet_web.py`, `uet_nlu.py`, `uet_answer.py`, `admissions.js`):** Truyền `last_turn_meta` rút gọn (`buildCompactLastTurnMeta`, `buildBoundedQueryBody <= 14 KB` để tránh vượt giới hạn `16 KB` khi nguồn có nhiều trích dẫn dài) qua `/api/query` tới `_inherit_style_adjust_grounding` nhằm giữ nguyên `year`, `effective_years`, `year_status`, `topic` và `citations`, giữ `[1]` nguyên vẹn qua `style_adjust`, đồng thời cấm thêm tính từ khen ngợi thiếu căn cứ và hạ `temperature` ở nhánh hội thoại/khám phá.
  5. **Độ chính xác RAG, Ảnh theo Thực thể, Địa điểm & Độ phủ (`uet_evidence.py`, `uet_media.py`, `uet_answer.py`):** Dùng chung `is_qualitative_detail_query` để bỏ qua `broad_programmes` (tránh xả bảng 20 chỉ tiêu) và chặn rơi nhầm vào `vague_clarify` với câu hỏi định tính môn học/chính sách; bổ sung `_entity_supported_by_turn` chặn ảnh khoa/KTX lệch ngữ cảnh; tách rạch ròi `KTX Hòa Lạc` (chưa có dữ liệu) với `KTX Mỹ Đình`; cập nhật nhãn `học bổng (NĐ 179)` và phạm vi loại trừ trên sidebar.
  6. **Hậu xử lý & UI/UX (`uet_answer.py`, `admissions.html`, `admissions.css`, `admissions.js`):** Lọc ký tự nhiễu cross-script (`_sanitize_output_text` và `postProcessResponse`), chuẩn hóa `[1] .` -> `[1].`, đồng bộ dấu thập phân phẩy tiếng Việt ngoài URL/code/số điện thoại/ngày tháng/tiếng Anh, lưu nhiều cuộc trò chuyện trong `localStorage` kèm thanh chuyển/xóa ở sidebar mà vẫn giữ `#new-chat` mở phiên trắng mới, và hiển thị phản hồi `Đã sao chép ✓`.
* **Kiểm chứng Tổng thể Sau Chỉnh sửa Cuối:**
  - [x] `pytest` (toàn bộ suite trừ file local pre-existing `tests/test_identity_vocabulary_cache.py`): **`3790 passed, 1 skipped`** (bao gồm toàn bộ `19` test trong `tests/test_uet_conversational_and_media.py` kiểm chứng cả 6 nhóm sửa lỗi và giới hạn kích thước payload `< 14,5 KB`).
  - [x] `node --check src\campusai\ui\scripts\admissions.js` PASS; `build_uet_frontend.mjs` build sạch không lỗi và không kèm secret.
  - [x] `check_uet_ui.py` trên Chrome thật: **`47/47 PASS`** (`0` provider attempts), cộng kiểm chứng Chrome CDP xác thực `localStorage` đa phiên, nút `Đã sao chép ✓`, chuẩn hóa `28,19`, `Công nghệ`, `[1].` và nhãn sidebar.

---

## 12. Autonomous `/goal` Hardening, Live Simulations & Final Candidate Freeze (2026-12-02)

* **Starting baseline:** Commit `b1edcc5ce66d082cd1c6a3587f9050c4c8bf410b` (`origin/main`).
* **Architectural & Generalizability Fixes (Zero Hardcoding, Preserving All Existing Gates & Locked Assets):**
  1. **Security & Trust Boundary (`src/campusai/rag/uet_answer.py`, `src/campusai/uet_web.py`):** Added `sanitize_last_turn_meta` (`_ALLOWED_META_UET_HOSTS`, bounded year/topic/status allowlists, HTTPS validation) at API ingress and cache-key binding (`_meta_cache_scope`, 8-turn `hist_tail`), wired effective year metadata into `_execute_sub_queries_parallel`, protected mixed-domain clauses against premature `outside_factual` rejection, and strengthened `VALIDATION_REPAIR` and prompt-injection resilience.
  2. **Extrema, Quantitative & Catalog Completeness (`src/campusai/rag/uet_direct.py`):** Rejected absent requested years (`2027 -> None`), supported cross-year extrema comparisons (`2025 vs 2026` / `2024 vs 2025` exact `Decimal` min/max per year with incomplete count disclosures), kept short domain tokens (`Y khoa`) and media programme patterns intact, and prevented score-band lookup collisions.
  3. **Named-Major Quota Retrieval & Referent Continuity (`src/campusai/rag/uet_evidence.py`, `src/campusai/retrieval/uet.py`, `src/campusai/rag/uet_nlu.py`):** Injected resolved `CN#` codes cleanly into targeted `collect_uet_evidence` queries and doubled `programmes` RRF boost so named-major quota lookups (`Công nghệ sinh học -> CN21: 60`) are not crowded out by Decree 179 scholarship rows; fixed greedy `_programme_subject` noise, added uppercase `IT` + 20 English programme translations, added plural referent inheritance (`"hai ngành đó"`), and prohibited hallucinated `"dự kiến"` wording on official 2020–2026 years.
  4. **Missing-Policy Disclosures, Rate-Limit Serialization & Fallback Purity (`src/campusai/rag/uet_grounded.py`, `src/campusai/rag/uet_answer.py`):** Expanded `_MISSING_EVIDENCE_CLAUSE_RE` and topic-noun tolerance inside ungrounded disclaimers (fixing `HTTP 502` on mixed Decree 179 + financial-aid queries while keeping strict uncited-rule blocking), serialized quota-governed `max_in_flight=1` sub-queries (`workers = 1` when `llm.quota` is present), deduplicated repeated fallback banners in `_dedupe_response_blocks`, and excluded unrelated tuition rows when `is_qualitative_detail_query` degrades under provider rate limits.
* **Verification:**
  - `pytest -q tests --ignore=tests/test_identity_vocabulary_cache.py`: **`3792 passed, 1 skipped`** (retaining all existing tests plus new regressions in `tests/test_uet_conversational_and_media.py`).
  - `scripts.dev.secret_scan`: **PASS**; `node --check src\campusai\ui\scripts\admissions.js` **PASS**; `build_uet_frontend.mjs` **PASS** (`secrets_included: false`); `scripts.evaluation.check_uet_ui`: **`47/47 PASS`** (`0` provider calls).
  - Multi-round live Chrome + `gemini-3.5-flash-lite` simulations (`evaluation/results/goal_sim_20261202/`, `goal_gen_v2_20261202/`, `goal_gen_v3_20261202/`, `goal_gen_v4_20261202/`, `goal_gen_v5_20261202/`, all verified genuinely unasked via `check_new_questions`, with local Git-ignored `attempts.sqlite3` and `videos/web-session.mp4` retained pending owner review).

---

## 13. Post-`e25ce4e6` Hardening: Style-Adjust Grounding, Cache Key Purity, Worker Cancellation & Tuition Units (2026-12-02)

* **Starting Reference:** Commit `e25ce4e6f3b40ec929162d9cdaf53585d7b002be` (`origin/main`).
* **Confirmed Active-Code Gaps Fixed (Zero Hardcoding):**
  1. **Grounded `style_adjust` Verification & Routing (`src/campusai/rag/uet_answer.py`, `src/campusai/rag/uet_nlu.py`, `src/campusai/rag/uet_intent.py`):** Replaced blind attachment of `src_cits[:5]` onto uncited/altered `style_adjust` outputs with `_resolve_citation_evidence` + existing `validate_grounded_response` verification (`uet_grounded.py`); expanded `recent_dialogue` assistant context limit (`360 -> 1200` chars on the last assistant message); prevented condense/summarize follow-ups (`"tóm tắt lại..."`, `"rút gọn..."`) from falling through empty-reply/non-NLU `banter` paths (`_deterministic_banter`) by routing `style_adjust` unconditionally through `_inherit_style_adjust_grounding` (with `_generate_grounded` repair or `style_adjust_unverified` fail-closed boundary).
  2. **Cache Key Scope Completeness (`src/campusai/uet_web.py`):** Expanded `_meta_cache_scope` to include `topic`, per-citation `page`, `section_id`, and `sha256(title|excerpt)[:16]` so identical PDF URLs across different pages/topics/excerpts cannot share cache entries.
  3. **Timeout & Worker Cancellation (`src/campusai/rag/uet_answer.py`):** Added `cancel_event` + explicit `fut.cancel()` + `pool.shutdown(wait=not cancel_event.is_set(), cancel_futures=True)` in `_execute_sub_queries_parallel` so queued sub-queries stop cleanly after deadline expiry without consuming Gemini quota.
  4. **Tuition Unit Normalization in Extrema (`src/campusai/rag/uet_direct.py`):** Matched any `"học phí"` key dynamically, scaled `"triệu"`/`"nghìn"` multipliers cleanly, and excluded non-annual `/tháng` / `/tín chỉ` rows from annual extrema comparisons.
* **Verification:**
  - `pytest -q tests --ignore=tests/test_identity_vocabulary_cache.py`: **`3793 passed, 1 skipped`** (`62.88s`, adding `test_style_adjust_validation_cache_scope_timeout_cancellation_and_tuition_units`).
  - `scripts.dev.secret_scan` PASS; `node --check src\campusai\ui\scripts\admissions.js` PASS; `build_uet_frontend.mjs` PASS; `scripts.evaluation.check_uet_ui`: **`47/47 PASS`** (`0` provider calls).
  - Live Chrome + `gemini-3.5-flash-lite` cohorts `goal_gen_v6_20261202` (`4` turns `S1..S4` PASS) and `goal_public_smoke_v2_20261202` (`Q1` `CN2` PASS live on `https://uet-admissions.vercel.app/`, `Q2` caught & led to fix #1 above; local MP4s retained pending owner review).

---

## 14. Intent-First Intelligence, Natural Conversation & Career Advisory Upgrade (2026-12-02)

* **Starting Reference:** Commit `6872b956e0f80c07a6c2d08d9df2e5e257207855` (`origin/main`).
* **Architectural Root Causes Addressed (Zero Hardcoding):**
  1. **NLU Intent Granularity & Fast-Path Guard (`src/campusai/rag/uet_nlu.py`, `src/campusai/rag/uet_intent.py`):** Added `career_advisory` (`career_query`) alongside `general_knowledge`, `task_refusal`, `banter`, `explore`, `admissions`, `mixed`, `style_adjust`, and `clarify`; expanded `_CONVERSATIONAL_NUANCE_HINT_RE` so conversational, arithmetic, concept-definition, and career-counseling turns never bypass full semantic NLU; removed programming-concept terms (`lập trình`/`python`/`javascript`) from `_OOS_TOPIC_CUES_RE`; added `_TASK_REFUSAL_CUE_RE`, `_CAREER_ADVISORY_CUE_RE`, and `_GENERAL_KNOWLEDGE_CUE_RE` in `classify_semantic_intent` (evaluated before TF-IDF `outside_scope` matching) while keeping offline non-LLM fallback contracts compatible with existing `outside_scope` boundaries.
  2. **Natural FIT–VNU-UET Persona, General Knowledge, Task Refusal & Career Advisory (`src/campusai/rag/uet_answer.py`):** Added safe AST-based arithmetic evaluation (`_safe_eval_arithmetic`) + `_general_knowledge_reply`, FIT-style `_task_refusal_reply` (separating refused execution from allowed concept explanation), and `_career_advisory_reply` (combining practical industry roles/skills/tradeoffs with verified UET facts keeping `[1]`/`[2]` markers verbatim and strictly prohibiting fabricated salaries, employment rates, corporate partners, or unverified UET syllabi); removed forced admissions redirects on emotional venting in `_deterministic_banter`; added whole-turn semantic guard before `_split_mixed_clauses` so multi-clause career/general/banter turns are not fractured into spurious `outside_scope` sections; trimmed non-Rector vice-rector lines before summarization when `rector_only` is requested in `_campus_explore_reply`.
* **Verification:**
  - `pytest -q tests --ignore=tests/test_identity_vocabulary_cache.py`: **`3794 passed, 1 skipped`** (`59.89s`, adding `test_comprehensive_intelligence_career_advisory_and_general_knowledge_upgrade` in `tests/test_uet_conversational_and_media.py` including Python 3.11 f-string syntax validation, polite arithmetic suffix handling, and math-anxiety/advice routing over named programme mentions).
  - `node --check src\campusai\ui\scripts\admissions.js` PASS; `scripts.dev.secret_scan` PASS; `node scripts\release\build_uet_frontend.mjs` PASS; `scripts.evaluation.check_uet_ui`: **`47/47 PASS`** (`0` provider calls); GitHub Actions `CI` and `UET Lite actual runtime` both verified GREEN on `57fc4f59`.
  - Live Chrome checks (`goal_intelligence_v1_20261202`, `goal_intelligence_v2_20261202`, and `https://uet-admissions.vercel.app/` cohort `goal_public_smoke_v4_20261202`, all preflight verified via `check_new_questions`, local MP4s retained pending owner review): offline/fallback paths verified clean arithmetic (`J1`), alien banter (`J4`), Rector-only precision (`I6`, `P2`), and empathetic venting without admissions redirect (`I7`); real `gemini-3.5-flash-lite` generation on live multi-turn career-advisory cohorts (`J2`/`J3`/`J5`) hit Google free-tier `Quota exceeded` and returned honest `degraded_fallback` notices; `goal_public_smoke_v4_20261202` exposed polite arithmetic suffix (`P1`) and named-programme anxiety phrasing (`P3`) under fallback routing, which were fixed and covered by regression tests right after.

## 15. Career advisory routing verification (2026-12-02)

Baseline `7a7e69b1` matched `origin/main` at inspection. The active public query path enters `make_uet_wsgi_app`, then `answer_uet`, which resolves a semantic plan before running the selected evidence and generation paths. The career branch sat after the shared evidence dispatch and reran work whose first result it discarded. Moving the career branch ahead of that dispatch should save redundant calls while preserving which evidence, conversation history, and response metadata the branch uses. The patch leaves retrieval, grounding rules, prompts, the provider configuration, quota controls, and UI code untouched.

The fixed offline cohort used the WSGI query entry point and stubbed the planner, evidence lookups, and advice generation. Its rubric required exactly one execution of the selected evidence path, one advice-generation call, and delivery of the selected evidence to that call. The four cases covered one admissions query, multiple admissions queries, campus exploration alone, and a plan with both admissions and campus queries. Baseline `0/4` passed because each selected lookup ran twice and the combined plan also ran a discarded campus lookup. The candidate passed `4/4`. Keep the change on the candidate branch. The existing admissions-first precedence still applies when a career plan asks for both kinds of evidence. No native call or latency savings were measured.

The full local suite passed `3,803` tests with `1` skip, including five pre-existing owner-local identity-cache tests. JavaScript syntax and the local secret scan passed. Public HTTPS returned `200` for the frontend and backend `/ready`. Readiness reported the reviewed November 29 snapshot, 2026 as the latest official year, and 2027 as provisional. The backend commit and current inference remain unverified. The historical acceptance results apply to their frozen candidate. [Baseline CI](https://github.com/trbk07/campusai-university-rag/actions/runs/46808110900) · [Baseline Lite runtime](https://github.com/trbk07/campusai-university-rag/actions/runs/46808110852) · [Post-T7 acceptance](benchmarks/uet/results/post_t7_final/report.md)

Offline review of the five `goal_intelligence_v2_20261202` and three `goal_public_smoke_v4_20261202` browser turns found that career prompts J2/J3/J5 received quota notices without actionable advice, and P3 received an admissions quota instead of advice. Their attempt journals, screen captures, and recording metadata were present. The two MP4s named by that metadata were absent from their recorded paths in this workspace. The review used saved development evidence without sending any questions. This pass used **0 native turns and 0 provider calls**. The [recovery ledger](benchmarks/uet/recovery/ledger.json) records `60/60` development turns, `53` provider calls, `3/3` technical groups and `2/2` generation configurations used.

Two offline controls exposed remaining issues. A generic assistive-technology career question containing “phát triển” matched the author intent before semantic planning. A synthetic career draft put an unsupported UET requirement beside an existing citation number and passed the marker-range check. Live frequency is unmeasured. Useful career advice during quota outages, grounded career synthesis, multi-intent completeness, current public inference parity, and the aspirational VDT score remain open.

The public site loaded in a fresh desktop Chrome session at 1440 × 1000 on December 2. The HTTPS navigation and backend readiness request returned `200`. The composer rendered, the year selector populated, and Chrome reported zero JavaScript exceptions and zero horizontal overflow. The public session sent no chat questions and used no provider calls. Its MP4 decoded all 18 frames and remains local pending owner review. The running backend commit and career fix still require a live chat test on a verified deployment. [Screenshot](docs/evidence/uet-public-readiness-20261202/public-ready.png) · [Browser trace and recording binding](docs/evidence/uet-public-readiness-20261202/trace.json) · [Candidate CI](https://github.com/trbk07/campusai-university-rag/actions/runs/46853690029) · [Candidate Lite runtime](https://github.com/trbk07/campusai-university-rag/actions/runs/46853717610)

The read-only lock inventory found `1,592` registry entries and `43` additional distinct attempt digests in the `168` retained journals selected by the existing preflight. Future live checks must consult both sources. This inventory did not alter the registry, journal, or held-out data.

## 16. Continuous-improvement intake and corpus candidate review (2026-12-05)

Read the owner's attached objective before inspecting the workspace. The December 5 production audit named in the objective could not be located in the accessible repository or by attachment filename. The source, runtime, and CI/CD documentation and the existing recovery receipts remain the references for this review. The recovery ledger records `60/60` native development turns, `3/3` technical groups, and `2/2` provider configurations used. This checkpoint used `0` public chat turns and `0` provider calls.

`587edd05` was the local `origin/main` reference. The existing working-tree candidate compares the 242-record frozen BM25 index with a 255-record expanded index using the same working-tree retrieval code. Its hypothesis is that the 13 added records improve retrieval for applicant-facing student information. On the candidate's fixed 12-question smoke check, at least one of the first five evidence records contained the expected text on `2/12` frozen and `12/12` expanded cases. This test measures text hits on a development sample. Its score cannot establish independent knowledge coverage, complete retrieval, or answer accuracy. The full working-tree offline suite passed `3,849` tests with `1` skip using a fresh workspace pytest temp path after a Windows permission error in the default temp location. JavaScript syntax passed.

**Decision: retain the expansion for offline review and withhold promotion.** The 13 added records list nine source URLs and nine source hashes. No original bytes matching those hashes were found in the two known raw stores checked. The scholarship PDF states that Article 8 first requires equal academic scores on the four-point scale before using the conduct score as a tiebreaker. The draft compresses this into an unconditional tiebreak sequence for applicants at the same award level. It also omits the monthly basis from Article 5 and leaves `block_index` without a verified physical page mapping. The draft's publication date differs from the date printed on the decision and needs a separately verified publication receipt. The regulations URL redirects to the handbook's index of regulations. Claims about transfer and dual-degree rules still need verification against the underlying regulation. [Scholarship regulation, Articles 5 and 8](https://2489013871.e.cdneverest.net/uet.edu.vn/2026/08/Quy-dinh-Hoc-bong-KKHT-UET-2026.pdf) · [UET regulations index](https://handbook.uet.vnu.edu.vn/noi-quy-quy-che)

The draft records and registry are local ignored inputs. The candidate builder depends on them, and the expanded test skips when the index is missing. The release image still uses the frozen Lite configuration. Before future promotion, retain auditable source snapshots, verify qualification conditions and per-page citations, and validate a reproducible candidate against a fresh independent cohort within an owner-approved allowance. The broader university-assistant scope in the attached objective requires reconciliation with the current undergraduate-admissions guardrail. The December 5 production audit, current runtime identity, and desktop/mobile real-inference gates remain open. No public deployment was performed.

### Scholarship source recovery

UET's publication page links the scholarship regulation and dates publication to August 10, 2026. The decision printed in the attachment is dated August 7, 2026. The downloaded three-page PDF has SHA-256 `df2cbc51876f7ab3b61a6601a82ec55e9711e17a87cc1c173a854c78b34c2dc8`, which differs from the digest recorded by the two draft rows. The downloaded PDF, three reviewed page-specific Vietnamese summaries, and receipt with both hashes and the draft row identities are preserved locally in `data/uet/review/scholarship-1931-20261205/`. The reviewed summaries distinguish monthly tuition, the 15-credit condition and final-semester rule, and the equal academic score prerequisite for the conduct-score tiebreak. [UET publication](https://uet.edu.vn/quy-dinh-ve-viec-xet-cap-hoc-bong-khuyen-khich-hoc-tap-tai-truong-dai-hoc-cong-nghe/)

For this source-specific offline check, the hypothesis was that replacing the two draft summaries with page-specific records would expose the correct physical page for each of three conditions. The in-memory index kept the other 253 rows and added three reviewed rows. The rubric required the exact reviewed record and physical page in the first five evidence results for each condition. The draft had no physical page binding for this PDF. All three checks passed at rank 1 on the review candidate, with `0` provider calls. Keep the reviewed supplement and receipt for offline use. The remaining eight source URLs, citation delivery through the deployed runtime, and independent acceptance still require verification before promotion.

### Tuition-relief provenance and reviewed BM25 snapshot

The August 12 UET notice for QH-2026 and the official Gazette PDF of Decree 238/2025/NĐ-CP confirm conditions abbreviated in the handbook draft. For the 70% reduction, both the student and at least one parent must have qualifying permanent residence. The exemption route for certain learners aged 16–22 requires first-degree study and eligibility for monthly social assistance. The cohort notice also lists students admitted through `cử tuyển`. All three conditions appear in the reviewed page-specific records. The undated handbook is retained for reference. The academic-year scope is tied to UET's cohort notice, which was readable through the web source but returned `403` when fetching raw HTML. The retained Gazette listing and 39-page PDF establish the governing text and physical pages 16–18. [UET QH-2026 notice](https://uet.edu.vn/huong-dan-thu-tuc-ho-so-mien-giam-hoc-phi-cho-sinh-vien-khoa-qh-2026/) · [Official Gazette](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-238-2025-nd-cp-46152/58861.htm)

Built and reloaded `uet-reviewed-study-costs-local-20261205` using the frozen 242 rows plus six page-specific records for scholarships and tuition relief. The 248-row snapshot, manifest, sources, review receipts, and raw downloads are local under `data/uet/review/tuition-relief-20261205/`. The draft expansion remains available as historical comparison. The hypothesis was that the reviewed additions would surface the three tuition-relief conditions without reducing strict retrieval on the existing admissions diagnostic. The three fixed source-specific probes required the matching PDF page and a qualifying text span in the first five results. The frozen index passed `0/3`, and the reviewed index passed `3/3` at rank 1. Under the separate 20-case development diagnostic and an identical BM25 rubric, both indexes retrieved all required records for `18/19` answerable cases and recognized `1/1` absence case. The common failure, `uet-methods-diagnostic-05`, returned a different year or topic from the gold scope. Keep the reviewed snapshot for offline work. The current public citation allowlists and Gazette browser link still require verification before release. No provider calls, public chats, or deployments were made.

### QH-2026 housing coverage and exploration diagnosis

The QH-2026 UET enrolment notice and its attached three-page guide confirm that first-year students applied through ONEVNU from August 12 through August 17, 2026. UET was allocated 1,981 places across Hòa Lạc B/C and the National Defense and Security Education Center. VNU's older article describes the QH-2024 registration portal and allocation. The draft used that historical article as general application guidance. The two source snapshots and three page-specific records are retained under `data/uet/review/housing-qh2026-20261205/`; the older article stays in the evidence folder as historical context. [UET enrolment notice](https://uet.edu.vn/thu-tuc-nhap-hoc-vao-truong-dai-hoc-cong-nghe-dhqghn-danh-cho-tan-sinh-vien-khoa-qh-2026/) · [UET housing guide](https://2489013871.e.cdneverest.net/uet.edu.vn/2026/08/2-Huong-dan-so-2-Thu-tuc-dang-ky-Tieu-chi-vao-Ky-tuc-xa.docx.pdf) · [VNU historical notice](https://css.vnu.edu.vn/trung-tam-ho-tro-sinh-vien-tiep-tuc-trien-khai-dang-ky-noi-tru-truc-tuyen/)

The 251-row local snapshot adds the three records to the 248-row reviewed study-cost snapshot. The hypothesis was that cohort-specific housing evidence would be retrievable without spilling into another cohort or disrupting the admissions diagnostic. Three fixed probes required the matching guide page and a qualifying span in the first five results for registration, contact, and priority. The previous snapshot passed `0/3`, and the housing snapshot passed `3/3` at ranks 1, 2, and 1. The 2027 negative control returned insufficient evidence without citing the 2026 guide. The 20-case admissions development diagnostic remained `18/19` answerable and `1/1` absence on both snapshots. Keep the housing snapshot for offline use.

The offline campus-exploration path still failed both housing probes, returning unrelated campus articles as an answer. `search_campus_overview` currently exits early for Hòa Lạc dormitory requests, and `_campus_explore_reply` builds citations from the separate overview and media catalogs. Adding rows to BM25 therefore cannot correct that branch. The next runtime change needs an authorized technical allowance and should preserve location and cohort checks while allowing reviewed housing evidence to reach this route. These local checks used zero provider calls. No deploy or current public chat behavior was verified.

### Official 2026–2027 tuition-rate appendix

Verified the undergraduate table and its notes against the rendered first two physical pages of the appendix to Decision 2377/QĐ-ĐHCN, dated September 21, 2026. The appendix lists monthly and per-credit rates for first-attempt modules in the curriculum and a separate per-credit column for repeats, grade improvement, free electives, and dual degrees. The standard row for QH-2023 onward and the ĐMKTKT row are separate. Page two explains which cohort and programme apply and how foreign-national students and higher-rate modules are treated. The frozen admissions rows remain the programme-specific published annual figures. No annual totals were inferred from monthly rates. The attachment, rendered review pages, extracted records, source hashes, and regression receipts are retained locally at `data/uet/review/tuition-rates-2377-20261205/`. [UET decision notice](https://uet.edu.vn/quy-dinh-dinh-muc-hoc-phi-cac-ctdt-nam-hoc-2026-2027/) · [Official appendix](https://2679558515.e.cdneverest.net/uet.edu.vn/2026/09/dinh-muc-hoc-phi-nam-hoc-2026-2027_tb-nguoi-hoc.pdf)

Built and reloaded the 254-row review snapshot. The hypothesis was that explicit billing-unit evidence could improve rate retrieval while preserving existing annual fee and admissions results. All three fixed tuition probes returned the exact appendix record and physical page at rank 1 (`0/3` on the prior 251-row snapshot). The earlier scholarship, fee-relief, and housing records still met the top-five page check on `9/9`. The admissions diagnostic remained `18/19` answerable and `1/1` absence under the same rubric. In a separate offline answer-path probe, the direct CN12 annual-fee result retained its original `38,000,000 VND` citation. The programme-specific per-credit question reached a local generation stub with both per-credit rates and the annual figure in the prompt. This confirms evidence availability and shows why a verified programme-to-rate link is needed. Keep the new snapshot for offline review. Generated answer correctness and public attachment delivery remain unverified. No provider calls or deployment occurred.

### QH-2026 programme-to-rate cross-check

The August 12 cohort notice and the September 16 semester notice agree that five QH-2026 codes use the standard programme group (`CN12`, `CN18`, `CN19`, `CN20`, `CN21`), and the remaining programmes in that cohort use ĐMKTKT. The cohort text matters. For example, the September notice places CN11 in the standard group for QH-2024, while CN11 falls under ĐMKTKT for QH-2026. [August cohort notice](https://uet.edu.vn/huong-dan-thu-tuc-ho-so-mien-giam-hoc-phi-cho-sinh-vien-khoa-qh-2026/) · [September semester notice](https://uet.edu.vn/nop-ho-so-mien-giam-hoc-phi-hoc-ky-i-nam-hoc-2026-2027/)

The cross-check joined `20/20` distinct 2026 codes from the frozen annual-fee records with the September appendix's two applicable rate rows, retaining the annual amount, first-attempt monthly amount, first-attempt per-credit amount, repeat-credit amount, and other-VNU-unit credit amount as separate fields. The older admissions catalogue gives a different group for `10/16` overlapping codes and lists CN16, which is absent from the reviewed QH-2026 annual-fee table. The reconciliation confirms CN12's appendix rate of `974,000 VND/credit` and CN11's appendix rate of `1,188,000 VND/credit` for first-attempt curriculum modules in the 2026–2027 academic year. No annual fee was calculated from a monthly or credit rate. [Undated admissions catalogue](https://tuyensinh.uet.vnu.edu.vn/tra-cuu/nganh-hoc/cac-nganh-tuyen-sinh/) · [2026–2027 rate appendix](https://2679558515.e.cdneverest.net/uet.edu.vn/2026/09/dinh-muc-hoc-phi-nam-hoc-2026-2027_tb-nguoi-hoc.pdf)

The 20-programme matrix, original undated catalogue, and digest are retained in `data/uet/review/tuition-programme-mapping-qh2026-20261205/`. Both cohort-specific pages were readable via web research, while original-HTML downloads returned `403`. Under the source snapshot rule in [UET_DATA.md](docs/UET_DATA.md), the mapping remains review evidence pending original bytes. The 254-row index and the serving paths were left unchanged. This review used zero provider calls.

### Government scholarship evidence for 2026 applicants

Verified the frozen UET programme table against its retained original bytes. It lists 18 of the 20 reviewed QH-2026 programme codes for the policy under Decree 179/2026/NĐ-CP. CN10 and CN18 do not appear in that table. Programme coverage and personal award eligibility are distinct. The December UET update describes preliminary checks under the decree and says talent and semiconductor programmes had not yet been included in that review pending formal approval. No individual student lists were downloaded. [Admissions programme table](https://tuyensinh.uet.vnu.edu.vn/ban-nen-biet/thong-tin-ve-cac-nganh-dao-tao-duoc-ap-dung-chinh-sach-hoc-bong-theo-nghi-dinh-so-179-2026-nd-cp/) · [UET implementation update](https://uet.edu.vn/kiem-tra-danh-sach-sinh-vien-du-tieu-chuan-duoc-huong-hoc-bong-theo-nghi-dinh-so-179-2026-nd-cp/)

Added six reviewed clauses from the official 12-page Gazette PDF to a separate 260-row BM25 snapshot. They cover approved-programme routes, the ordinary undergraduate selection routes, renewal, monthly amounts, duration and payment, and effective dates. The raw PDF, Gazette listing, source hashes, records, and receipts are retained locally at `data/uet/review/government-scholarship-179-20261205/`. [Official Gazette](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-179-2026-nd-cp-469620.htm)

The hypothesis was that the decree clauses would surface for four fixed probes covering initial eligibility, renewal, monthly amount, and duration. The rubric required the exact reviewed clause and physical page in the first five results. The previous snapshot passed `0/4`. The reviewed snapshot passed `3/4`; the ordinary initial-eligibility clause ranked 14 even though the route correctly resolved `scholarships`. This isolates the observed miss to ranking. The admissions diagnostic stayed at `18/19` answerable and `1/1` absence. Keep the reviewed clauses and reject this snapshot for promotion until the initial-eligibility case is addressed. No questions were sent to a provider, and no public ranking or answer claims follow from these checks.

### National scholarship thresholds by admissions year

Verified the signed Decision 2780/QĐ-BGDĐT as reproduced by the Government Portal. The 15-group threshold tables apply to the national top-30% route in Decree 179. For example, the Máy tính group threshold is `24.30` for 2025 and `23.85` for 2026; Công nghệ thông tin is `22.50` in both years. The two year-specific records retain the source page and the other eligibility conditions in context. The original four page images, record hashes, and 262-row review snapshot are retained locally at `data/uet/review/government-scholarship-2780-20261205/`. [Decision 2780 and appendix](https://xaydungchinhsach.chinhphu.vn/quyet-dinh-2780-qd-bgddt-ve-muc-diem-xet-huong-chinh-sach-hoc-bong-voi-cac-nam-tuyen-sinh-2025-va-2026-119260922171403565.htm)

The review crosswalk could join 17 of 18 listed UET codes to a table group using both the UET group label and the published major-code prefix. CN17 is unresolved: the UET table pairs major code `7520107` with the electrical, electronics and telecommunications group, which Decision 2780 lists as `75202`. The matrix records this discrepancy and withholds a CN17 threshold pending authoritative confirmation. It does not assign the two codes absent from the UET scholarship programme table. [UET programme table](https://tuyensinh.uet.vnu.edu.vn/ban-nen-biet/thong-tin-ve-cac-nganh-dao-tao-duoc-ap-dung-chinh-sach-hoc-bong-theo-nghi-dinh-so-179-2026-nd-cp/)

The fixed threshold probes required the exact year and appendix page within the first five evidence results. The previous snapshot passed `0/4`. The new snapshot passed `4/4` at ranks 2, 3, 3, and 4. The 2027 control selected neither earlier table. The existing admissions diagnostic stayed at `18/19` answerable and `1/1` absence. The earlier initial-eligibility clause remained at rank 14, so retain the threshold evidence for offline review and continue to withhold promotion. No live query, provider call, or deployment occurred.

### Robotics scholarship classification and transition

The ministry's Decision 1596 appendix places Kỹ thuật Robot (`7520107`) in Kỹ thuật cơ khí và cơ kỹ thuật (`75201`). Decision 1826's scholarship appendix independently places the six-digit form `520107` in the same group. Article 4(2) of Decision 2778 preserves Decision 1826 for programmes still using the previous catalogue under the transition. Circular 74 applies the new catalogue to cohorts beginning January 1, 2027. Together these sources support `23.60` as the published 2026 threshold for the ministry's Robotics group under Decision 2780. UET's public CN17 article still names the electrical, electronics and telecommunications group, whose 2026 threshold is `24.35`. Retain both claims with their sources and hold any answer about UET's actual processing or an individual award pending institutional confirmation. [Ministry pilot catalogue](https://naem.edu.vn/uploads/document/1717984349_qd-1596-ban-hanh-danh-muc-thi-diem-762024.pdf) · [Decision 1826](https://xdcs.cdnchinhphu.vn/446259493575335936/2026/6/29/1826-qd-bgddt-2e3b5-1782717682747719644250.pdf) · [Decision 2778 signed articles](https://cdn.thuvienphapluat.vn/uploads/DanLuat-BanAn/2026/9/qd-2778-bgd.pdf) · [Circular 74](https://xdcs.cdnchinhphu.vn/446259493575335936/2026/9/20/74-2026-tt-bgddt-signed-33a7b-1789877028896174508116.pdf)

Decision 1826's appendix lists 111 distinct codes. The exact code comparison matches `17/18` listed UET programmes, including CN17. CN13 uses `7520406`; the appendix's explicitly named Energy Engineering row uses `520135`. CN13 requires a separate pilot-code applicability check under the appendix footnote. An exact-code miss alone does not establish exclusion. The original PDFs, six inspected page renders, four reviewed records and the 266-row snapshot are retained under `data/uet/review/government-scholarship-catalogue-20261205/`.

Three fixed catalogue probes tested whether the exact authority and physical page appeared in the top five. The previous snapshot passed `0/3`, and the reviewed snapshot passed `2/3`. For the missed Decision 1826 probe, the serving path appended `CN17` to the query. With the same index, topic, year, and retrieval depth, the unexpanded query ranked the ministry appendix first; the serving query ranked it eighth. This demonstrates a query-expansion regression on the probe. The admissions development diagnostic held at `18/19` answerable and `1/1` absence. Keep the reviewed sources offline and withhold runtime promotion. The runtime correction still requires a renewed technical allowance. No provider calls, public chats or deployment occurred.

### Cumulative corpus verification and citation release gate

Reconstructed the six sequential BM25 snapshots and their source registries byte-for-byte from the frozen 242 records and seven retained record batches. The final snapshot contains 266 unique chunk identities. All `24/24` additions are bound by SHA-256 to 11 originals. Two further original page images document the signed Decision 2780. The additions have no duplicate normalized text within the group or against the frozen corpus. The separately reviewed QH-2026 tuition mapping remains outside the index because its cohort notice snapshots are missing. [Cumulative corpus receipt](docs/evidence/uet-corpus-review-20261205/review.json)

The hypothesis for the citation check was that any newly indexed source used by the current runtime must yield a clickable source card and retain its reference through the follow-up metadata sanitizer. The fixed cohort was the 24 new records and one frozen PDF control. The check replayed the actual JavaScript URL selection and Python sanitizer from tracked `587edd05` and from the working tree, with no browser or network. The frozen control passed both checks. For the new records, tracked code passed `0/24` frontend links and `0/24` follow-up references. The working tree passed `6/24` frontend links and `0/24` follow-up references. The six links are the UET CDN scholarship and housing documents. The working-tree frontend source card still rejects the separate tuition CDN and government domains, and the Python sanitizer drops every new reference. Keep the 266-row snapshot local. A reviewed citation policy needs to cover both display and follow-ups before the index can be considered for independent answer and public verification. Gate decisions remain pending on the exhausted recovery allowance and release authorization.

### Chromium fixture verification at the target viewports

Ran the existing Chromium UI fixture on the current working tree at `1440×900` and `390×844`. All `47/47` controls passed, including keyboard drawer dismissal and focus restoration, source links to physical PDF pages, response copying, the missing-evidence state, quota and provider-error feedback, abort, and composer reset. Chrome reported zero JavaScript exceptions. The first run ended before checks when the sandbox reset the loopback DevTools connection. The permitted loopback rerun completed using the existing fixture without changing runtime code. It sent zero provider calls and zero public requests.

The receipt binds the source hashes, HTTP trace, both screenshots, and the actual Chromium MP4. All `76/76` encoded frames decoded. The recording remains local pending owner review. The fixture shows that the sidebar still uses hard-coded coverage copy stating that Hòa Lạc dormitories and KKHT scholarships are outside the corpus. That copy needs to be reconciled with the selected candidate before any new sources ship. This fixture verifies browser behavior under controlled responses. Public runtime identity, actual inference, public citation delivery, and independent accuracy remain open. [Chromium fixture receipt](docs/evidence/uet-corpus-review-20261205/chromium-fixture.json)

### IELTS conversion scope and range diagnosis

Reproduced `uet-methods-diagnostic-05` on the frozen 242-row and local 266-row indexes without changing the bank, gold, runtime, or source. Both indexes placed the exact reviewed conversion record first. The diagnostic fails the topic requirement: asking for “bao nhiêu điểm” matches the generic cutoff cue as well as the explicit IELTS conversion intent, so the scalar topic is unset despite the correct 2026 year and evidence. The natural-grounded path reached a local stop at generation with all four required source spans in its prompt. A TOEFL conversion control reproduced the same scope collision. A genuine conversion-plus-cutoff control still retrieved evidence for both topics. This is primarily scope and direct-path dispatch, so expanding source coverage cannot fix it. [IELTS offline diagnosis](docs/evidence/uet-corpus-review-20261205/ielts-routing.json)

Removing the generic point phrase in an offline paraphrase restored the `methods` route and the deterministic 10-point conversion answer. This exposed a separate range bug. The direct formatter takes the first IELTS number and volunteered only the `1.25` bonus for the `7.0–8.0` band. The same `7.5–9.0` question also overlaps the verified `1.5` band for `8.5–9.0`. Both single-score controls selected the correct individual band. The original amended admissions PDF matched its frozen source digest. No questions were sent to a provider and no answer score changed. A future fix should preserve explicit mixed requests and keep conversion and bonus scales and conditions distinct. The runtime stays unchanged pending a renewed technical allowance. [Amended UET admissions PDF, page 3](https://tuyensinh.uet.vnu.edu.vn/wp-content/images/Thong-tin-tuyen-sinh-DHCQ-nam-2026-dieu-chinh.pdf#page=3)

### 2027 HSA source freshness and temporal isolation

The December 5 review of VNU's HSA announcements and UET's admissions portal did not locate a published 2027 HSA schedule, a final 2027 format decision, or a UET 2027 cutoff. The archived July outlook matched the reviewed hash and remains provisional. VNU Decision 4207 reorganized the former digital education and testing institute as the Institute for Quality Management and Testing effective September 1, 2026. The decision and its digest are retained locally. This organizational update establishes the current institute name and does not change the 2027 exam status. [VNU's July outlook](https://vnu.edu.vn/hsa-2026-dhqghn-tiep-tuc-nang-cao-chat-luong-ky-thi-danh-gia-nang-luc-theo-huong-chuan-hoa-hien-dai-post40331.html) · [VNU HSA announcements](https://idt.vnu.edu.vn/tin-tuc/tin-tuc-hsa) · [VNU Decision 4207](https://cdnportal.vnu.edu.vn/data/0/documents/2026/08/20/upload_2/4207-qd-dhqghn-2026.pdf)

Four fixed deterministic controls on each of the frozen and reviewed indexes passed `8/8` under the same temporal rubric. Both profiles kept 2026 as the latest official year, marked 2027 HSA registration and format as provisional, withheld the 2027 CN1 cutoff, and kept provisional 2027 HSA evidence separate from the official 2026 CN1 cutoff in a mixed-year answer. The 2026 value of `25/30` was verified against UET's published table. The fallback wording makes a stronger claim about internal schedule finalization than the public material establishes. Future wording should report the publication status. No index or runtime change was made. No provider calls or public chats occurred. [Temporal check receipt](docs/evidence/uet-corpus-review-20261205/hsa-2027-freshness.json) · [UET 2026 cutoff notice](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-diem-trung-tuyen-dai-hoc-chinh-quy-vao-truong-dai-hoc-cong-nghe-dhqghn-nam-2026/)

### 2026 HSA conversion table and threshold response

The archived and December 6 captures of UET's official notice agree on all 66 HSA-to-A00 mappings. They cover integer HSA scores from 65 through 130 for the 2026 admissions cycle. For example, HSA 105 converts to 26.75 on the 30-point scale. Section 1 instructs applicants to add applicable bonus and priority points to the converted score when calculating the admissions score. UET publishes a separate entry threshold by programme. The frozen index contains the notice's threshold rows and omits its HSA conversion table. [UET admissions notice, sections 1 and 3](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-nguong-bao-dam-chat-luong-dau-vao-va-quy-doi-diem-trong-xet-tuyen-dhcq-nam-2026/)

Added two lookup records and one formula record to a separate 269-row BM25 snapshot. The hypothesis was that the exact score and year would appear in the first five evidence results for each of five fixed 2026 probes. The frozen 242-row and previous 266-row snapshots surfaced none of the required rows. The 269-row snapshot surfaced all five at ranks 6, 6, 9, 6, and 6, so top-five retrieval remained 0/5. The 2025 and 2027 controls selected no 2026 conversion record on any snapshot. The established diagnostic remained 18/19 answerable and 1/1 absence across all three snapshots.

A separate mixed HSA and IELTS probe for CN12 returned the official threshold of 24 on all three snapshots, leaving the requested comparison unanswered. The mixed request retrieved none of the new conversion records. Keep the source and reproducible snapshot locally and withhold index promotion. The evidence identifies an ingestion omission, a ranking shortfall, and an incomplete direct response. No provider calls, public chats, or deployment occurred. [Offline review receipt](docs/evidence/uet-corpus-review-20261205/hsa-conversion-20261206.json)

### HSA conversion routing and answer completeness

Traced the same five fixed conversion probes through each retrieval pool. The primary methods pool already returned every exact table chunk in the top five, at ranks 2, 2, 3, 2 and 2. The generic methods and entry-threshold lookups contributed none of those chunks. The round-robin merge sent all five below the top five, to ranks 6, 6, 9, 6 and 6. For these probes the observed ranking loss occurs at evidence-pool merging.

The mixed CN12 question took a single entry-threshold route. With a programme code present, that route filters out methods records, so the 2026 conversion and formula never reached the formatter. Supplying those two verified records directly to the formatter in a controlled offline run still returned only the threshold of 24. Both the routing decision and the direct lookup need to account for the requested comparison. The trace was reproduced byte for byte. Keep the reviewed rows and withhold promotion. No runtime files changed during the trace, and no provider calls or public chats occurred. [Routing trace receipt](docs/evidence/uet-corpus-review-20261205/hsa-routing-trace-20261206.json)

### December 6 release acceptance checkpoint

The public frontend and backend readiness endpoint each returned HTTP 200 over verified TLS. The backend reported the November 29 corpus, 2026 as the latest official admissions year, and 2027 as provisional. Readiness did not identify the backend commit. No public chat request or provider call was sent. The historical six-gate result belongs to its frozen November candidate. Current inference, independent quality, and public runtime parity remain unverified. [Public frontend](https://uet-admissions.vercel.app/) · [Backend readiness](https://campusai-uet-admissions-api.onrender.com/ready) · [Historical independent report](benchmarks/uet/results/post_t7_final/report.md)

The full working-tree suite reran with 3,849 passes, zero failures, and one skip because the local Windows account cannot create symlinks. JavaScript syntax passed. All six browser fixture source hashes and all five recording, screenshot, and trace hashes still match. The local 269-row index contains 27/27 new rows tied to 12 retained originals. The receipt records each gate and its scope, the locally modified inputs, and the one skipped test. Keep the reviewed index local. Release acceptance remains open. [Acceptance receipt](docs/evidence/uet-corpus-review-20261205/release-acceptance-20261206.json)

### Development Recall@5 across the frozen and reviewed indexes

Replayed the same 80 Dev80 questions offline against 242, 266, and 269 rows. All three snapshots returned complete reviewed evidence in the first five results for the same 68 of 70 answerable questions. The hypothesis that the additions preserve established Dev80 evidence is supported on this cohort. Top-five ordering changed on 31 of 80 turns from 242 to 269. For one consequential previously unjudged hit, the review checked the frozen missing evidence requirement against the returned text. The hit is a CN13 intake quota entry and supplies no evidence about CN8 scholarship eligibility. The original gold and judgments remain unchanged.

The 97.14% development result uses current working-tree retrieval and the original development questions. The unresolved HSA merge and citation-delivery findings still prevent promoting the reviewed corpus. Holdout data was left unopened and no public chats or provider calls were made. [Paired development comparison](docs/evidence/uet-corpus-review-20261205/dev80-comparison-20261206.json)

### QH-2026 tuition programme tiers and semester payment notices

Retained the August 12 UET notice from the official VNU mirror. The source confirms that CN12, CN18, CN19, CN20, and CN21 use the standard tuition group for QH-2026. The other 15 programmes in the frozen 2026 admissions list use ĐMKTKT. A separate programme-tier record now binds this mapping to the captured HTML in a 270-row local snapshot. The annual admissions figures and the September appendix's monthly and per-credit rates remain separate. [Official cohort notice](https://uet.vnu.edu.vn/huong-dan-thu-tuc-ho-so-mien-giam-hoc-phi-cho-sinh-vien-khoa-qh-2026/) · [Official rate appendix](https://2679558515.e.cdneverest.net/uet.edu.vn/2026/09/dinh-muc-hoc-phi-nam-hoc-2026-2027_tb-nguoi-hoc.pdf)

The same fixed cohort-tier probes moved from 0/3 to 3/3 at rank 1 for the mapping alone. The CN11 economic-technical rate ranked seventh in the named-programme probe, and the standard rate ranked seventh in the tier comparison. The QH-2024 control did not select the QH-2026 mapping. The 20-case admissions diagnostic gave identical outcomes. Keep the reviewed index local. [Reproducible review receipt](docs/evidence/uet-corpus-review-20261205/tuition-cohort-20261206.json)

The later November 17 payment implementation notice lists November 15, 2026 through January 5, 2027 as the regular semester I payment window. The earlier November 5 notice gave November 10 as the planned start. January 25 is the latest date for an approved financial-hardship deferral. Neither date probe retrieved the required deadline in the top five. The original payment notices could not be downloaded, so their dates remain in the audit receipt and outside the index. No individual student records were opened, and no provider call or public chat occurred. [Earlier planned window](https://uet.edu.vn/thu-hoc-phi-cua-sinh-vien-trong-hki-nam-hoc-2026-2027/) · [Later implementation notice](https://uet.edu.vn/trien-khai-thu-hp-cua-sinh-vien-trong-hki-nam-hoc-2026-2027/)

### Tuition collection schedule and routing

The official VNU mirror provided the original September cohort, November 5 preliminary collection, and November 17 implementation notice HTML. The September notice independently confirms the August QH-2026 programme tiers. The November 17 notice governs the indexed semester I payment window and approved deferral. Four new records cover the regular deadline, hardship deferral, monthly payment options, and how advance payments offset the balance. The conflicting preliminary dates were retained for audit and excluded from the 274-row local snapshot. [September cohort notice](https://uet.vnu.edu.vn/nop-ho-so-mien-giam-hoc-phi-hoc-ky-i-nam-hoc-2026-2027/) · [November 5 preliminary notice](https://uet.vnu.edu.vn/thu-hoc-phi-cua-sinh-vien-trong-hki-nam-hoc-2026-2027/) · [November 17 implementation notice](https://uet.vnu.edu.vn/trien-khai-thu-hp-cua-sinh-vien-trong-hki-nam-hoc-2026-2027/)

Exact evidence in the first five results improved from 0/4 to 2/4. The ordinary deadline and monthly payment options ranked first. The deferral and offset requests asked about a semester using “kỳ I 2026–2027” without the explicit academic-year label. The resolver treated the two numbers as separate years and requested clarification. Adding “năm học” to each offline control restored the academic period and placed both matching records first. The direct lookup still answered the ordinary deadline request with an annual tuition summary even though the correct date was first in evidence. The adjacent-year controls retrieved none of the new rules, and the 20-case admissions diagnostic stayed at 18/19 answerable and 1/1 absence. Keep the source-bound records local. No student lists, holdout queries, provider calls, public chats, or deployments were involved. [Tuition collection receipt](docs/evidence/uet-corpus-review-20261205/tuition-collection-20261206.json)

### Citation delivery across the 274-row review snapshot

Verified the retained source digest for all 32 reviewed additions, covering 14 distinct originals. Replayed the actual source-card URL selector, browser metadata compactor, backend sanitizer, and corpus citation resolver, with a DOM stub and one frozen physical-page control. Both tracked and working-tree code made all eight newer HSA and tuition HTML records clickable and recovered their original witness text on follow-up. Seven of the eight recoveries also returned other indexed records from the same source URL. This checks witness delivery for selected records and leaves semantic citation accuracy unmeasured.

For all 32 additions, tracked code produced 8/32 clickable links and retained 8/32 follow-up references. The working tree produced 14/32 links and retained 8/32 follow-up references. The frontend preserved the physical page on six of the earlier 24 PDF citations, and the backend retained none of those 24 references. The frozen control passed both stages. Keep the locally reviewed corpus and its exact PDF bindings. Citation delivery for the earlier PDF records remains open. No real browser session, provider call, or public chat was used for this component replay. [Citation delivery receipt](docs/evidence/uet-corpus-review-20261205/citation-delivery-20261206.json)

### Official UET publication pages and PDF citation binding

Retained the VNU mirror pages for the QH-2026 housing guide, the merit scholarship regulation, and the 2026–2027 tuition-rate appendix. All three pages link to the existing CDN attachment. None supplies a separate PDF on the mirror host. The enrolment notice and the first physical page of the linked guide both give August 12–17, 2026 as the ONEVNU registration window for the UET QH-2026 intake. [Housing notice](https://uet.vnu.edu.vn/thu-tuc-nhap-hoc-vao-truong-dai-hoc-cong-nghe-dhqghn-danh-cho-tan-sinh-vien-khoa-qh-2026/) · [Merit scholarship publication](https://uet.vnu.edu.vn/quy-dinh-ve-viec-xet-cap-hoc-bong-khuyen-khich-hoc-tap-tai-truong-dai-hoc-cong-nghe/) · [Tuition rate publication](https://uet.vnu.edu.vn/quy-dinh-dinh-muc-hoc-phi-cac-ctdt-nam-hoc-2026-2027/)

Tested whether a dual citation with the official article and the original PDF attachment could preserve page links and follow-up evidence using the existing components. Six of nine citations retained their exact PDF page link. For the three tuition rows, the frontend appended a PDF page fragment to the HTML article after rejecting the attachment host. The server accepted all nine article URLs and removed all nine PDF attachment URLs. The follow-up resolvers recovered zero full original PDF excerpts with their source digest. Reject replacing PDF citations with landing pages and retain the existing page bindings. No runtime or index change occurred. [Mirror and citation receipt](docs/evidence/uet-corpus-review-20261205/citation-mirrors-20261206.json)

### Merit scholarship rates for the 2026–2027 academic year

Retained UET's November 25 publication and verified all six rows and all 18 monthly amounts. For standard programmes in QH-2023 through QH-2026, the published Khá, Giỏi, and Xuất sắc rates are VND 3.6, 3.7, and 3.8 million per month. For ĐMKTKT over the same cohorts, they are VND 4.4, 4.5, and 4.6 million. The source separately lists four QH-2022 groups. The November 23 provisional-round notice refers to the existing merit scholarship regulation and separates the assessed semester (2025–2026 semester II) from the payment semester (2026–2027 semester I). It states that funding limits can prevent awards even when grades and conduct meet the requirements. No individual award lists were opened. [Published rate table](https://uet.vnu.edu.vn/quy-dinh-muc-hoc-bong-khuyen-khich-hoc-tap-cho-sinh-vien-dai-hoc-he-chinh-quy-trong-nam-hoc-2026-2027/) · [Provisional-round notice](https://uet.vnu.edu.vn/danh-sach-cac-sinh-vien-du-kien-dat-hoc-bong-kkht-trong-hoc-ki-i-nam-hoc-2026-2027/)

Added three source-bound rate records to the separate 277-row local snapshot. Exact top-five rate evidence improved from 0/4 to 4/4 for the same cohort, grade, and programme-group probes. The comparison found both rules at ranks one and two. Both adjacent academic years excluded the new records, and the existing admissions diagnostic stayed at 18/19 answerable and 1/1 absence. The deterministic answer check stopped at the generation boundary without a provider call. Retain the local rates and keep the provisional notice outside the index. Independent answer and release verification remain open. [Merit scholarship review receipt](docs/evidence/uet-corpus-review-20261205/merit-scholarship-rates-20261206.json)

### December 4 implementation notice for Decree 179 scholarships

Retained the original UET notice from the official VNU mirror. The preliminary review covered QH-2025 and QH-2026 under Article 5(3) and (6), with feedback due by the end of December 6, 2026. UET deferred the talent and semiconductor programmes in this round pending formal programme approval. The notice describes subsequent council review, budgeting, and the funding and guidance required before monthly payment. It does not identify how UET resolved the CN17 classification discrepancy or the CN13 pilot-code question. The original ministry guidance letter 8456/BGDĐT-GDĐH remained unavailable in accessible public sources. No student lists or feedback forms were opened. [Official UET notice](https://uet.vnu.edu.vn/kiem-tra-danh-sach-sinh-vien-du-tieu-chuan-duoc-huong-hoc-bong-theo-nghi-dinh-so-179-2026-nd-cp/)

Added two public process records to a 279-row local review index. Under the same three fixed probes, top-five institutional evidence increased from 0/3 to 3/3, at ranks 1, 1 and 2. The 2027 control did not retrieve the December 2026 review, and the existing admissions diagnostic outcomes were identical between snapshots. Keep these records local and keep personal award and programme classification questions subject to authoritative confirmation. No provider call, public chat, or deployment occurred. [Implementation review receipt](docs/evidence/uet-corpus-review-20261205/government-scholarship-implementation-20261206.json)

### CN13 Energy Engineering pilot-code evidence

UET's curriculum calls Energy Engineering with major code 7520406 a pilot programme. UET's 2026 admissions scholarship table lists CN13 under Engineering Physics with the same code. Decision 1826 uses six-digit major codes after dropping the initial degree digit. Its page-six note puts pilot programmes in the group sharing the first four digits. For CN13, 7520406 becomes 520406, whose 5204 prefix matches Engineering Physics on page five. The same-named 520135 row belongs to a different prefix. Decision 2780 publishes 24.35 for the Engineering Physics group in 2026 for the national top-30% selection route. This source-backed mapping does not establish an award or confirm UET's handling of an individual application. [UET curriculum](https://uet.vnu.edu.vn/chuong-trinh-dao-tao-nganh-ky-thuat-nang-luong-8/) · [UET scholarship programme table](https://tuyensinh.uet.vnu.edu.vn/ban-nen-biet/thong-tin-ve-cac-nganh-dao-tao-duoc-ap-dung-chinh-sach-hoc-bong-theo-nghi-dinh-so-179-2026-nd-cp/) · [Decision 1826](https://xdcs.cdnchinhphu.vn/446259493575335936/2026/6/29/1826-qd-bgddt-2e3b5-1782717682747719644250.pdf) · [Decision 2780](https://xaydungchinhsach.chinhphu.vn/quyet-dinh-2780-qd-bgddt-ve-muc-diem-xet-huong-chinh-sach-hoc-bong-voi-cac-nam-tuyen-sinh-2025-va-2026-119260922171403565.htm)

Added the curriculum designation and the two separately paginated ministry witnesses to the 282-row local snapshot. Three single-source probes moved from 0/3 to 3/3 within the first five. The integrated CN13 applicant question still retrieved none of the programme designation, group row, four-digit rule, or 2026 threshold table. The existing admissions diagnostic remained 18/19 answerable and 1/1 absence. Keep the source evidence locally and withhold promotion. No provider call or public chat occurred. [CN13 review receipt](docs/evidence/uet-corpus-review-20261205/cn13-scholarship-classification-20261206.json)

### Ministry guidance and semiconductor programme approvals

Recovered the original eight-page Ministry of Education and Training letter 8456/BGDĐT-GDĐH dated November 25, 2026. Page two requires both ministry programme approval and inclusion of the major in the published Decree 179 catalogue. Individual applicants must also meet the corresponding programme standards and Decree 179 conditions. Approved programmes outside the catalogue follow the separate route identified in Article 9(3) of Decree 334. Page five permits concurrent Decree 179 and merit scholarships under Decree 66 when the student independently qualifies for both. Other scholarships funded by the state budget follow Article 4(3) of Decree 179. [Official ministry letter](https://sdh.hcmus.edu.vn/wp-content/uploads/2026/11/CV-8456-Bo-GDDT-Huong-dan-doi-soat-du-toan-HB-179.pdf)

Verified four undergraduate or level-6 engineering entries for UET in Decision 923 and a separate master's entry. Decision 3301 identifies two UET undergraduate programmes in the second-round appendix, Electronics and Telecommunications Engineering (520207) and Materials and Microelectronics Engineering under Materials Engineering (520309). These approvals establish Programme 1017 participation. UET's December 4 preliminary review still excluded the talent and semiconductor programmes from that round. A combined unique programme count and individual awards were not inferred. [Decision 923](https://tuyensinh.uet.vnu.edu.vn/wp-content/images/Moet.-Phe-duyet-DS-CTDT-tham-gia-CT-phat-trien-nguon-nhan-luc-ban-dan-2030.pdf) · [Decision 3301](https://forum.uit.edu.vn/uploads/short-url/2QPkY3doaTqPOm90Mf7Vs28CVSf.pdf) · [UET preliminary review](https://uet.vnu.edu.vn/kiem-tra-danh-sach-sinh-vien-du-tieu-chuan-duoc-huong-hoc-bong-theo-nghi-dinh-so-179-2026-nd-cp/)

Added four page-bound source records to the 286-row local snapshot. Exact top-five evidence improved from 0/5 to 4/5, with single-source ranks 1, 1, 2 and 5. The combined programme-approval and scholarship question retrieved neither required witness. The admissions diagnostic remained at 18/19 answerable and 1/1 absence. Keep the evidence local. No provider call, public chat, or deployment occurred. [Ministry guidance receipt](docs/evidence/uet-corpus-review-20261205/decree179-ministry-guidance-20261206.json)

### Robotics admissions code by cohort and Circular 80 safeguards

UET's 2025 admissions publication records CN17 Robotics under major code 7520217. For the 2026 cohort, the updated admissions PDF and official admission-results table use 7520107. The 2026 PDF's historical table still shows 7520217 alongside the 2024 and 2025 figures. This reconciles the use of two code values across publications. UET's 2026 group label still differs from the ministry's Robotics group. The published code transition does not establish which group UET used for scholarship processing. [2025 admissions PDF](https://tuyensinh.uet.vnu.edu.vn/wp-content/images/Thong-tin-tuyen-sinh-DHCQ-nam-2025-QHI.pdf#page=5) · [2026 admissions PDF](https://tuyensinh.uet.vnu.edu.vn/wp-content/images/Thong-tin-tuyen-sinh-DHCQ-nam-2026-cap-nhat.pdf#page=6) · [2026 results](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-diem-trung-tuyen-dai-hoc-chinh-quy-vao-truong-dai-hoc-cong-nghe-dhqghn-nam-2026/)

Verified the signed Circular 80. Article 2(4) preserves scholarship rights already determined before catalogue updates. Article 3 includes students admitted through other methods if they have the required THPT exam results and meet the dataset conditions. Article 4 uses the actual Mathematics result plus the two highest available results among Physics, Chemistry, Biology, and English. It excludes priority points, bonus points, and converted scores. [Signed Circular 80, pages 2–4](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/10/80-2026-bgddt.signed.pdf#page=2)

Added four records to the 290-row local snapshot. Under five fixed probes, strict evidence retrieval improved from 1/5 to 4/5. The 2025 and 2026 code comparison found both cohort-specific records at ranks one and two. The mixed HSA question retrieved the alternate-method provision at rank two and the scoring rule at rank eight. The admissions diagnostic remained at 18/19 answerable and 1/1 absence. Keep the new evidence local while the combined evidence and citation issues remain open. No provider call, public chat, or deployment occurred. [CN17 and Circular 80 review](docs/evidence/uet-corpus-review-20261205/cn17-code-transition-20261206.json)

### Development retrieval after the 290-row expansion

Compared the frozen 242-row index and the reviewed indices through 290 rows on the same Dev80 evidence units. The two offline protocols measure the original lexical retrieval and the application evidence assembler, both with the same user-turn history. Exact Recall@5 fell from 68/70 to 67/70 for each protocol between 269 and 290 rows. The only lost case asked for the CN15 annual fee. Its required VND 44 million annual figure moved from rank 4 at 269 rows to rank 5 at 270 and rank 7 at 274, where the semester-payment records entered the corpus. It remained at rank 7 at 290. The direct local answer still returned the correct annual fee and citation. Supplemental judgments resolved ambiguous source hits using the existing evidence rubric. The gold and original judgments stayed frozen.

Verified SHA-256 provenance on all 48 added records against 22 retained originals and found no normalized exact duplicate among the additions or against the frozen 242 records. The 290-row snapshot remains local. Annual rates, per-credit rates, cohort tiers, and payment procedures need to retain their requested scope during evidence selection. This was an offline development comparison with no held-out access, provider calls, or public chats. [Expanded Dev80 review](docs/evidence/uet-corpus-review-20261205/dev80-expanded-20261206.json)

### Decree 179 after transfers and second programmes

The ministry's December 1 reply explains that first-time review uses official admission into a covered field in the common admissions round for that year. A later change to a covered field or enrolment in a second programme does not automatically establish entitlement. The percentile for a single subject combination does not substitute for the national top-30% comparison by discipline group. The retained government reply contains only anonymized policy facts and remains outside the index. [Ministry reply on the Government Portal](https://chinhsachonline.chinhphu.vn/sinh-vien-chuyen-nganh-hoac-hoc-song-bang-co-duoc-xet-hoc-bong-theo-nghi-dinh-179-94134.htm)

Circular 80 requires institutions to update and reconcile scholarship records after a transfer and apply the continuing-eligibility rules. The student does not file a separate scholarship continuation request. Letter 8456 covers a transfer between schools from an ineligible to an eligible field. The receiving institution checks the decree, the programme standard for the enrolment year, and recognized study results. The previous review outcome does not automatically carry over. Letter 8456 also directs institutions to use existing records for review without requiring a separate scholarship application. [Circular 80, page 7](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/10/80-2026-bgddt.signed.pdf#page=7) · [Ministry letter, pages 4–5](https://sdh.hcmus.edu.vn/wp-content/uploads/2026/11/CV-8456-Bo-GDDT-Huong-dan-doi-soat-du-toan-HB-179.pdf#page=4)

Added three page-specific rules to a 293-row local review snapshot. The same three offline questions about continuing after a transfer, changing schools from an uncovered major, and the separate scholarship application requirement improved from 0/3 to 3/3 in the first five results. The established evidence diagnostic remained 18/19 answerable and 1/1 absence. Retain the review evidence locally. No personal student data was retained, and no provider call, public chat, or deployment occurred. [Transfer and application review](docs/evidence/uet-corpus-review-20261205/decree179-transfer-dual-degree-20261206.json)

### National admissions rules for 2027 and UET publication status

The signed Circular 95 sets a maximum of five admissions methods per institution and three per programme and mode of study from 2027, falling to two per programme and mode in 2028. Direct admission and the designated recruitment route are excluded from these counts. Articles 1–9 take effect on January 1, 2027. An institution that previously used bonus points under Circular 06 may continue in 2027 up to a total of 0.50 on the 30-point scale and must explain its use. The circular ends institutional bonus points from the 2028 admissions cycle. The UET admissions portal still showed its 2026 programme publications on December 6. The reviewed sources did not confirm UET's programme-level methods, quotas, or cutoffs for 2027. [Method limits](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/11/95-bgddt.signed.pdf#page=2) · [Effective date](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/11/95-bgddt.signed.pdf#page=12) · [Bonus-point transition](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/11/95-bgddt.signed.pdf#page=13) · [UET admissions portal](https://tuyensinh.uet.vnu.edu.vn/)

Tested a single national method-limit record against the 293-row local baseline. The national question retrieved the new source at rank one. The same addition moved the resolver's latest official year from 2026 to 2027. It removed the only evidence for the latest CN1 cutoff, relabelled the explicit 2026 result as historical and the empty 2027 result as official, and inserted a national methods record at rank three for the provisional HSA schedule. The five observations reproduced with the committed resolver. Keep the signed source and verification locally and reject this encoding. The serving index needs to distinguish national policy applicability from UET publication status before using these records. [Circular 95 source and evidence review](docs/evidence/uet-corpus-review-20261205/national-admissions-2027-20261206.json)

### National applicant eligibility and UET score thresholds

From January 1, 2027, Circular 95's revised national applicant-source rule has several routes. One requires at least 15/30 from the three THPT graduation exam subjects in an admissions combination, or Mathematics, Literature and another exam subject. The clause exempts applicants who graduated in 2025 or earlier and defines other qualifying routes in points b–đ. UET identifies 24 as its 2026 CN1 entry threshold after conversion, including regional and applicant-group priority, and 25 as the final cutoff. Each figure measures a different requirement. The reviewed sources still did not establish a UET CN1 threshold for 2027. [National requirement](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/11/95-bgddt.signed.pdf#page=3) · [UET's 2026 threshold](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-nguong-bao-dam-chat-luong-dau-vao-va-quy-doi-diem-trong-xet-tuyen-dhcq-nam-2026/) · [UET's 2026 cutoff](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-diem-trung-tuyen-dai-hoc-chinh-quy-vao-truong-dai-hoc-cong-nghe-dhqghn-nam-2026/)

On six fixed offline probes, encoding the national rule as an official 2027 entry threshold found the national witness for one of two policy questions. It also replaced the 24-point UET witness for the latest CN1 threshold with the national record and supplied that record as the only evidence for the unpublished 2027 threshold. Both the provisional and null-year variants matched the baseline on all six probes, so neither provided the new evidence. The graduate-exception question triggered clarification under every variant because the resolver treated the graduation and application years as two unresolved admissions seasons. Preserve the signed evidence outside the serving index. Safe integration requires separating jurisdiction, the application season, and the applicant's graduation year. [Applicant eligibility review](docs/evidence/uet-corpus-review-20261205/national-applicant-eligibility-20261206.json)

### Programme-wide audit of 2026 thresholds and final cutoffs

Reconciled all 40 values for the 20 programmes against UET's captured 2026 tables, including the threshold row spans and the published cutoff tie-break fields. Both the frozen 242-row and reviewed 293-row indexes gave source-bound direct answers for all 20 standalone threshold questions and all 20 standalone cutoff questions. With the wording “ngưỡng đầu vào và điểm chuẩn,” all 20 joint questions returned only the threshold. The resolver removes the explicitly named cutoff when it detects “ngưỡng,” so the cutoff row never enters the evidence pool. [Official threshold table](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-nguong-bao-dam-chat-luong-dau-vao-va-quy-doi-diem-trong-xet-tuyen-dhcq-nam-2026/) · [Official cutoff table](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-diem-trung-tuyen-dai-hoc-chinh-quy-vao-truong-dai-hoc-cong-nghe-dhqghn-nam-2026/)

The existing “điểm sàn” wording and an in-memory topic-restoration diagnostic each returned both labelled scores and both exact source rows in 20/20 cases. Both displayed the cutoff first even when the question asked for the threshold first. Preserve this regression cohort for an authorized routing and formatting change. The diagnostic used the local answer entry point with the provider boundary closed and semantic NLU skipped. [Programme score audit](docs/evidence/uet-corpus-review-20261205/programme-score-audit-20261206.json)

### Applicability of the 2026 cutoff tie-break criteria

UET's results notice applies the tie-break to applicants with the same admissions score at the end of the list. Lower bonus points take precedence, followed by a higher preference ranking. CN19's row also identifies the published boundary (25.67, bonus points at most 0.5 and preference rank at most 7). CN1's row leaves its programme-specific tie-break cell blank. The reviewed HTML manifest selected the table. The note is a separate block that the parser already extracts. [UET's 2026 results and notes](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-diem-trung-tuyen-dai-hoc-chinh-quy-vao-truong-dai-hoc-cong-nghe-dhqghn-nam-2026/)

Added the original note as one source-bound record in a 294-row local review snapshot. Exact top-five evidence rose from 0/6 to 4/6 on the fixed tie-break questions. The broad rule reached rank 14 and entered the captured prompt. The CN19 question phrased only as “tiêu chí phụ” still missed both required records. The general note displaced the CN19 row at rank one on a plain cutoff question, while the direct answer still gave the original programme value and citation. The established admissions diagnostic stayed at 18/19 answerable and 1/1 absence. Retain the candidate locally while the remaining intent and ranking failures are open. [Cutoff tie-break review](docs/evidence/uet-corpus-review-20261205/cutoff-tiebreak-20261206.json)

### December 8 local recovery candidate

The reviewed 2026 threshold source snapshot matches the official page by SHA-256. Its frozen manifest selected the threshold section and omitted the HSA conversion table. The separate lexical overlay now retains both parallel sets of conversion columns as individually cited records and preserves the baseline snapshot. The candidate adds 66 HSA values and one formula to the existing 255-record expanded base. Local browser observations confirmed direct and follow-up HSA lookups, an out-of-range reply, score revisions around programme cutoffs, academic-year qualifiers, and retention of an arithmetic result alongside cited tuition in a shortened reply. The local candidate disables the external provider. Production activation, combined tie-break completeness, and remaining advising and scope issues are open.


### December 8 tie-break and follow-up verification

The official cutoff notice includes a priority note that is independent of
programme-specific table cells. The opt-in lexical overlay adds that note
under a separate topic, without displacing score rows on ordinary lookups.
Within the same year and source, explicit tie-break lookups can cite both
records. At the cutoff boundary the assistant requests missing bonus points
and keeps the user's score and preference when the answer supplies them.
This change is scoped to the reviewed candidate and preserves the pinned
production defaults.

### Quality recovery verification (2026-12-09)

- PR #1 merged at `6372ca23`. Validated local HSA conversion, cutoff tie-break rules and independent dormitory and club intents against the reviewed 323-item corpus.
- The Lite packaging change verifies the archive and index hashes at build time. Both embedded profiles passed the isolated Linux runtime check in GitHub Actions ([frozen](https://github.com/trbk07/campusai-university-rag/actions/runs/48130681946), [candidate](https://github.com/trbk07/campusai-university-rag/actions/runs/48130675599)). The frozen profile is still the default.
- Production readiness reports the frozen snapshot. Final conversational acceptance with the candidate corpus and production provider remains open, along with ambiguous school codes, unknown programmes, fallback relevance and production-only UI checks.

### Production conversation follow-up triage (2026-12-09)

Reviewed the retained 50-turn production cohort after deployment. The observed failures point to shared routing and response-policy gaps: the private-submission policy could short-circuit a separate factual request in the same message; short-answer intent recognition missed natural “keep these scenarios/only the second part” phrasing; monthly savings arithmetic required an explicit “per month” phrase even when a savings period was given; and the affiliation response unnecessarily included the author's student identifier. Updated mixed-intent routing and the NLU instructions, broadened style-adjust intent recognition, allowed a bounded savings-period calculation from a prior verified tuition record, and removed personal author details from the affiliation answer while preserving the explicit author lookup.

Local verification passed 83 tests across the policy, conversational/media, optimization, and QA regression modules, plus syntax compilation and focused routing probes. The reviewed-overlay module was not runnable in this environment because `pdfplumber` is unavailable. The 50 production questions remain locked; no live replay or production response claim is made for this patch. A fresh independently authored live cohort and deployed parity check remain open.

The first pushed build additionally exposed a real regression in the new academic-year follow-up case: `requested_academic_period` required a single extracted year even though a valid labelled period contains two years. The resolver now recognizes one labelled/conventional academic period before handling standalone years, and savings calculations take the period's starting admissions year. The exact production wording `năm 2026-2027` also needed the preceding `năm` marker to be treated as an academic period. A direct probe against the frozen candidate index now returns the cited 38,000,000 VND annual tuition and the explicitly estimated 3,800,000 VND/month. The four local regression modules still pass (83 tests); a direct answer probe also passes. The reviewed-overlay module's PDF build imports are unavailable in this workstation, but the corrected `d43a711` CI completed successfully across all four test matrix jobs; the Lite runtime gate also passed. The public page returned HTTP 200 and the API returned `/health=ok` and `/ready=ready` with the expected corpus snapshot. These endpoints do not report a source commit, so production commit parity and post-fix live answers remain unverified. The locked 50-question cohort was not replayed; a fresh cohort is still required for conversational production acceptance.

### Final acceptance audit (2026-12-09)

The current closeout remains **NOT_MET**. The [closeout audit](docs/UET_CLOSEOUT_AUDIT.md)
separates historical release evidence from current production failures and
pending acceptance gates. The first local HSA fix recovers explicit table-first
conversions against the pinned 323-record index without generation, and refuses
to interpolate or substitute a different year. The historical release receipt
and locked evaluations remain intact.

The local cutoff follow-up change preserves independently named thresholds
and cutoffs, then resolves score and preference revisions within an
unambiguous recent programme and season. Four reserved development turns
improved from 0/4 to 4/4 in a matched provider-disabled comparison. Full local
regression is 3,890 passed and 18 skipped. Production read-only checks still
cannot bind the backend build. [Cutoff receipt](docs/evidence/uet-closeout-20261209/offline-cutoff-receipt.json).

The local tuition follow-up change separates an intake modifier from an
enrolment request, preserves programme exclusions during retrieval, and
uses the verified annual fee to explain units and compute personal savings
after one clearly labelled starting balance. Three reserved development turns
improved from 0/3 to 3/3 in the matched provider-disabled comparison. Full
local regression is 3,892 passed and 18 skipped. [Tuition receipt](docs/evidence/uet-closeout-20261209/offline-tuition-receipt.json).

The local provider change preserves safe retry metadata when partial verified
answers are composed, excludes degraded results from caching, and stops
additional generation after a definitive provider failure in governed
sub-queries. Three focused regressions and all five isolated Chrome checks
passed. Full local regression is 3,895 passed and 18 skipped. The cooldown
test used an upstream fixture, with no native calls or deployment.
[Provider receipt](docs/evidence/uet-closeout-20261209/offline-provider-receipt.json).

The local inline formatter preserves multiplication operators while retaining
Markdown emphasis. Chrome passed 52 fixture checks and 10 separate responsive
table, history and retry checks. The full local suite passed 3,954 tests with 18
skipped. The paired Dev80 lexical replay retained 68/70 confirmed source-witness
recall at 5 with identical ranks on the same expanded index. The source and
artifact hashes are in the [local receipt](docs/evidence/uet-closeout-20261209/offline-ui-retrieval-receipt.json).
The [closeout audit](docs/UET_CLOSEOUT_AUDIT.md#native-and-public-acceptance-proposal)
records the proposed native cohorts, free-tier preflight and release evidence.

### Tested Lite image and documentation audit (2026-12-10)

Candidate `5e6c200` passed the full GitHub Actions matrix and the manual Lite
OCI build, runtime and artifact-binding checks. The 512 MiB, one-CPU startup
check reached readiness in 0.444 s with 48,947,200 bytes peak process RSS and
zero provider calls. [Tested OCI identity](docs/evidence/uet-closeout-20261210/tested-lite-oci.json).
A public read-only check matched the Vercel JS to `ebbaa4e` and observed the
expanded corpus on the Render readiness endpoint. Candidate deployment and
production performance remain open. The README now scopes historical local
checks and preserves distinct acceptance, development and exploratory results.

Controlled WSGI checks on the pre-quota baseline, post-quota reference and
`5e6c200` candidate passed 6/6, 4/6 and 6/6 respectively. The reference reused
a contextual answer twice, lowering fixture call counts from four to two at
the expense of context isolation. Both the original and candidate retained the
zero-call standalone cache hit and verified tuition lookup. The matched G3
development draft replays preserved 32/32 valid drafts and blocked 6/6 negative
controls at all three commits. [Comparison and limits](docs/evidence/uet-closeout-20261210/offline-routing-g3-comparison.json).

### Independent acceptance preflight (2026-12-10)

The read-only preflight verified the 40-turn draft against `ccbfc4e`'s exact
CI-tested OCI archive and rechecked the canonical registry and 168 retained
journals. No exact repeats were found and no provider request was made.
Independent gold review, native development comparison and real acceptance
remain open. [Offline receipt](docs/evidence/uet-closeout-20261210/independent40-offline-verified.json).

The current quota implementation passed eight focused tests for concurrent
admission, quota accounting, restart and failure handling. The loopback KV
fixture recorded 7 EVAL requests on a one-call flow, 13 with a repair and 1 on a
denial. These figures are fixture measurements. Current hosted usage and
restart durability remain open.
[Local quota receipt](docs/evidence/uet-closeout-20261210/local-quota-preflight.json).

The December 10 static parity check matched HTML and CSS and found that public
JavaScript still matches `ebbaa4e`. The production gate remains open. The
runtime notes record the verified platform rollback limits and the paired
frontend/backend evidence still needed.
[Runtime and recovery](docs/UET_PUBLIC_RUNTIME.md#current-comparison-and-release-recovery).

### Expanded independent acceptance benchmark (2026-12-10)

The post-release acceptance draft now spans 200 turns across 80 standalone
questions and 30 four-turn conversations. The established percentage gates
apply to the expanded denominators. Historical cohorts and receipts retain
their original counts. The exact lock and OCI preflight passed. Independent
review, free-tier entitlement and live execution remain open.
[Distribution, scoring and evidence](docs/UET_CLOSEOUT_AUDIT.md#expanded-post-release-acceptance-benchmark).

### Source-backed HSA comparisons and quota efficiency (2026-12-11)

The packaged source already contains the HSA percentile column. Its header
was overlooked by the structured reader, and comparison requests could lose
one of the requested values. The candidate reads both verified rows, compares
their scores, and handles table endpoints before semantic planning when the
request is unambiguous. This path consumes no provider calls or AI admission
slots. The application retains the existing reasoning route for wider questions.
[Measurement and limits](docs/UET_CLOSEOUT_AUDIT.md#hsa-table-efficiency).

### Conversational scope and relevant UET follow-ups (2026-12-13)

The previous prompts welcomed casual conversation and brief explanations but
gave no clear stopping point for sustained unrelated discussion. The semantic
planner and conversational generators now share one scope policy. The planner
sends its instructions separately from dialogue through the active provider
client. When a request goes beyond scope, the assistant should offer one
relevant UET next step when the user's interests support it. Brief social
replies, reassurance and definitions remain direct. Mixed requests retain
verified handling for the UET part.

The regression test checks the instruction and dialogue separation across
turns in the existing planning call. The local Chrome UI fixture passed all
52 checks with zero provider calls. Real-model compliance and production
behaviour remain unverified.

### Scope follow-up after production observation (2026-12-13)

Release `05b79bc` matched the `7c5b474` Git tree, and the first eight-turn
production scope diagnostic returned four passes and four partials. The main
planner emitted task refusals directly, so instructions in the prose fallback
could not shape their tone, relevance or language. Career advice could also
name specific UET options while receiving only unverified disambiguation labels.

The candidate shares refusal guidance across both paths, honours explicit
language requests and rejects clearly mismatched refusal prose without a provider
retry. When the planner proposes UET study options, the server now confirms
their names and codes against official catalogue rows and attaches the actual
sources in the existing advice flow. Catalogue citations establish programme
identity. Curriculum or practical experience requires separate evidence.
A fresh development cohort checks these behaviours after deployment.

The first production retest verified the sourced programme choices and response
language. It also surfaced a generic offer after a repeated refusal and a
mixed-intent bridge that contradicted its cited combination lookup. The
follow-up separates the refusal from an optional next step and checks the
step's anchor against recent user turns. Combination codes stay in the
evidence-backed part of a merged admissions response.

The subsequent production diagnostic found that a request for two sourced
programme recommendations could still enter campus exploration when the
interest involved robotics. The planner now marks a standalone programme
selection explicitly. The dispatcher prioritises catalogue-backed advice
for that selection even if the planner also proposes campus exploration.

### Official curriculum evidence for programme comparisons

The production recommendation on `bb9ff73` cited the admissions catalogue
for CN9 and CN2 but inferred an emphasis on audio processing. The catalogue
confirms programme identity, while the faculty's cohort-specific curricula
provide the actual course and track names. The candidate matches the
admissions row's national major code to an applicable archived curriculum,
projects only published names and citations, and names missing coverage.
The source extract includes canonical URLs and hashes of the retained
originals. This is targeted coverage for the two reviewed curricula.

Career questions about roles, everyday work and AI continue through the
conversational advice route. They use industry examples and distinguish
automation of tasks from predictions about entire jobs or UET outcomes.

The first production retest confirmed the source-backed comparison and the
missing-source boundary. A follow-up nevertheless detached its negative
claim from the cited curricula, and a career answer opened with an
unsupported frequency claim. The follow-up now reuses packaged curriculum
sources from the immediately preceding programme comparison, and career
prose is instructed to begin with examples of roles and tasks.

A later follow-up exposed a second failure mode: the planner mistook
“cite the real source even if the detail is missing” for a request to
fabricate. A source-check question after a recognised official curriculum
citation now stays in the curriculum route even if the planner labels it
a refusal. That exception requires both a published-source anchor and a
specific lookup frame.
