# Archived UET v3.0 contract

Verbatim UTF-8 snapshot of root `plan.md` at commit `b9b036e7a0c8fbb353a0d9209fabfac3f63e3a31`. The fenced payload preserves all original wording, checkboxes, design rules and security clauses. Its relative paths retain their original repository-root base; all local Markdown targets were checked without altering the payload. This archive does not create a new execution plan. Current execution: [root plan](../plan.md). Historical progress: [execution log](UET_EXECUTION_LOG.md).

``````markdown
# CampusAI — UET Admissions Assistant | Master Plan v3.0 — Public Web Demo

> **Phạm vi:** trợ lý tư vấn tuyển sinh đại học chính quy Trường Đại học Công nghệ, ĐHQGHN (VNU-UET). 1 developer, public read-only admissions chatbot, tiếng Việt là chính; không phải hệ thống SaaS đa người dùng.
> **Mục tiêu:** giải quyết đa số câu hỏi tuyển sinh thực tế với câu trả lời đúng, đủ, có nguồn, ổn định; không phát triển hệ thống hỏi đáp PDF tổng quát.
> **Kế hoạch duy nhất:** thay thế phạm vi thực thi của `plan.md` cũ và `plan_campusAI.md` (lưu trong lịch sử Git). Lịch sử, artifacts, question locks và điểm cũ không bị thay đổi. Không tuyên bố goal Universal RAG-95 trước đây đã PASS.
> **Ngân sách đề xuất:** 10 ngày × 4–5 giờ (46 giờ công sức dự kiến, gồm buffer), cho repo hiện có. Dự trù 8–12 ngày làm việc; nếu xây từ đầu, khoảng 50–70 giờ; ưu tiên hoàn thành P0, không mở thêm scope. Thời gian tải model, quota và nguồn không khả dụng có thể phát sinh blocker. Đây không phải cam kết đạt metric.
> **Nền audit:** public commit `4eba88241c7fe4d2742d1c84d472ec0a3c59786c` (27/11/2026); đọc cùng hai plan do owner cung cấp. Kiểm tra lại working tree thực tế trước khi triển khai. Các trạng thái bên dưới là yêu cầu, chưa phải kết quả của phiên bản UET.

## Verified implementation status — 29 November 2026

The roadmap below remains the acceptance contract. A task's implementation does not imply that its gate has passed. The [quality and release report](docs/UET_FINAL_REPORT.md) records the current evidence and limitations.

| Milestone | Verified progress | Remaining gate |
| --- | --- | --- |
| D1 audit | Canonical origin/Git identity, active runtime/import boundary and year/topic support matrix documented | Hosting allocation/account remains unresolved |
| D2 corpus | Preserved pilot/source candidates; 242-record reviewed-source candidate with award conditions, physical-page fragments and source metadata | Broader historical/topic coverage and final release manifest |
| D3-D5 quality | Frozen 80/40 bank; selected development Recall@5 66/70 and packing 68/70; historical baseline20 complete at 11/20 and dev40 stopped at 28/40; final bounded trial reviewed at 2/7 complete responses | Answer completeness NOT MET; 4/4 retrieval variants and 2/2 generic trials consumed; buffer 0; no held-out run |
| D6 UI/backend | Read-only UET app; 47/47 Chrome provider-feedback fixture checks; durable admission/ingress, bounded Waitress and exact-origin static build; seven fresh qualification-trial provider successes | Native completeness/absence explanations remain incomplete; deployed TLS/proxy/persistence and external mobile inference unverified |
| D7-D8 acceptance/QA | Qualification source d892b664: 43 focused and 3,558 root offline PASS/1 skip; all six exact-source CI jobs PASS; seven fixed native turns collected and source-reviewed; isolated Python 3.12 setup 3,533 PASS/7 skips | Strict fresh response completeness 2/7; final held-out NOT RUN because readiness NOT MET; Python 3.14 full-OCR failure retained |
| D9–D10 public release | Free-tier preflight documented; actual frozen-index Linux startup verified at 11.926 seconds/2.20 GB sampled RSS | Authenticated Vercel and eligible backend hosting, security gates, public HTTPS inference |

Current status: `LOCAL_MVP`, acceptance incomplete. No final answer-accuracy score, public URL or DONE claim. Hosting remains unresolved; continue independent local work. Do not upgrade accounts, buy resources or change the embedding model to bypass the hosting constraint.

### Completed work tracker — updated after each verified task

Checked items below describe completed, bounded tasks. The D1–D10 checkboxes retain their full acceptance scope; partial implementation does not complete a milestone or gate. Evidence is consolidated in [UET_FINAL_REPORT.md](docs/UET_FINAL_REPORT.md). The current handoff is [UET_CHECKPOINT.md](docs/UET_CHECKPOINT.md).

- [x] D1: preserve historical evaluation artifacts, inspect the canonical lock registry and retained attempt journals, and pin the legacy rollback commit.
- [x] D1: verify canonical `origin`, disable legacy remote pushes, and preserve the owner's Git identity.
- [x] D1/D8: record the initial offline regression and secret scan; run the generation/context tree regression (3,403 tests passed).
- [x] D2: collect the official-source snapshot (711 URLs, 702 successful responses) and retain raw hashes.
- [x] D2: implement reviewed HTML tables with merged-cell expansion and source/year/row provenance.
- [x] D2: build the separate 205-record pilot using pinned real BGE-M3; visually verify subject/certificate rows and their conditions.
- [x] D3: implement a minimal UET retrieval → complete-record packing → generation → source validation service, separate from legacy academic routing.
- [x] D3: verify the existing Free Tier model through actual inference; retain profile and durable quota state.
- [x] D4: record the original retrieval diagnostic (11/11 answerable, 1/1 absence) and separate methods diagnostic (8/8); these are development diagnostics only.
- [x] D5: implement structured Vietnamese claims, literal support-quote checks and server-owned citations; document the remaining semantic-validation limits.
- [x] D5: implement bounded user-only follow-up context with explicit year/topic/programme switches and regression checks.
- [x] D6: implement the read-only UET HTTP/UI path, responsive drawer and citation cards; pass 28/28 controlled browser checks with screenshots/trace/video.
- [x] D6: record a slower actual-inference browser probe: three supported answers and one corpus-absence response, including a follow-up; retain its evidence; owner reviewed and authorized deletion of the 114.79-second MP4 on 29 November.
- [x] D8: pass all CI test, packaging and container jobs for `fbc4ab02` ([CI evidence](https://github.com/trbk07/campusai-university-rag/actions/runs/46216246475)).
- [x] D9: complete hosting preflight and record the missing owner account/backend allocation; public deployment remains blocked.
- [x] D2: build the separate 237-record amended-source candidate; verify supersession, preserve 150 unaffected records exactly and publish the [extraction receipt](docs/evidence/uet-source-20261129/receipt.json).
- [x] D4: verify the amended-source candidate on existing development questions offline: 19/19 answerable evidence hits and 1/1 absence; zero provider calls, no final accuracy claim.
- [x] D8: pass 3,408 offline tests after the amended-source changes (77.75 seconds); secret scan passed.
- [x] D2/D5: preserve cross-page award-bonus restrictions and programme pilot footnotes with exact physical-page fragments; reject quotes spanning fabricated page joins.
- [x] D2/D6: attach source titles/retrieval metadata and 11 source-declared publication dates; expose source dates and separate page links in citations without guessing missing dates.
- [x] D6/D8: pass 32/32 controlled browser checks and 3,411 offline tests for the conditions changes; retain the startup-failure receipt and successful screenshot/trace/video evidence.
- [x] D8: verify all six CI jobs for `c6af3203` ([CI evidence](https://github.com/trbk07/campusai-university-rag/actions/runs/46218774860)).
- [x] D8: verify all six conditions-candidate CI jobs for `dd20f8eb` ([CI evidence](https://github.com/trbk07/campusai-university-rag/actions/runs/46220446313)).
- [x] D8: delete the reviewed native-probe MP4 after explicit owner authorization and hash verification; retain screenshots, trace and recording metadata.
- [x] D3: freeze the source-bound 80/40 bank with fact-family/whole-conversation separation, critical/version flags and preselected fresh native cohorts; [commitment](benchmarks/uet/bank_commitment.json). Same-agent authoring/scoring is disclosed; baseline native predictions were collected only after the commitment.
- [x] D4: run the offline retrieval ablation on all 80 frozen dev turns; BM25 62/70, dense 61/70, hybrid 63/70 strict Recall@5; serving packing 64/70. Reranker unavailable locally; no provider or held-out calls. [Raw ranks, judgments and scores](benchmarks/uet/results/ablation/scores.json).
- [x] D8: pass 3,432 offline tests after the bank/ablation work (61.35 seconds), including negative controls for split leakage, physical-page quotes, missing conditions and unjudged candidates; preserve immutable bank bytes across Git checkouts.
- [x] D8: verify all six bank/ablation CI jobs for `a4b004e6` ([CI evidence](https://github.com/trbk07/campusai-university-rag/actions/runs/46222732012)).
- [x] D8: verify all six native-observation CI jobs for `66f1bcc7` ([CI evidence](https://github.com/trbk07/campusai-university-rag/actions/runs/46224740689)).
- [x] D3/D8: add actual-browser development-cohort observation and guarded continuation with durable locks, exact ranks/packing/drafts/provider stages, video readiness and fixed-primary enforcement; 22 focused checks and 3,438 full offline tests passed.
- [x] D5: replay the saved CN18 draft offline and isolate literal-year and fragment-boundary validation failures without a provider call or weakened guard; [diagnostic](benchmarks/uet/results/native-baseline-20261129/draft-replay.json).
- [x] D3: collect all 20 preselected native baseline turns once on the unchanged candidate; 19 provider attempts, two provider overloads, six validation failures and 12 HTTP-200 responses. Semantic review is separate from HTTP success; [completed raw summary](benchmarks/uet/results/native-baseline-20261129/completed-summary.json).
- [x] D5: review completed baseline semantics: 11/20 complete responses, 8/17 complete cited answers, 9/9 supported emitted citation cards; six validation failures, two provider errors and one incomplete answer. This is development evidence, not final acceptance.
- [x] D5/D6: expose source-year/fragment contracts, retain numeric/quote guards, distinguish HTTP 502 validation failures from provider 503, and pass 34/34 actual-browser fixture checks with video/trace; zero provider calls.
- [x] D3/D8: audit all 20 baseline locks and verify the distinct preselected dev40 questions against 117 retained journals; preserve the failed/interrupted attempt rule.
- [x] D4: evaluate three bounded eligibility variants offline; retain explicit programme/subject scoping with shared conditions. Known-witness serving Recall@5 66/70 (baseline 63/70), packing 68/70 (64/70); four programme recall regressions remain. Historical known-witness figures; the complete common-qrels follow-up is recorded below. No final gate claim. [Comparison](benchmarks/uet/results/eligibility-explicit-20261129/witness-comparison.json).
- [x] D8: pass 3,457 offline regression tests (34.93 seconds) after source-contract, error-message and eligibility changes; preserve full JUnit evidence.
- [x] D1: document the active UET runtime boundary, retained legacy import coupling and year/topic support matrix with reviewed record counts and known coverage gaps.
- [x] D8: verify all six remediation CI jobs for `69bd4656` ([CI evidence](https://github.com/trbk07/campusai-university-rag/actions/runs/46226748964)).
- [x] D6/D8: pass 13 offline HTTP boundary checks: deny legacy mutations/private paths, validate request caps, deny foreign origins, isolate session histories, preserve no-store/security headers and health under query contention. Public rate/daily-budget/ingress gates remain open.
- [x] D6: retain and review the stopped native development check: 28/40 collected once; 20 complete delivered answers among 28 collected, five provider errors, one validation failure and two incomplete answers. Remaining12 NOT_RUN; no complete-cohort/final score. Preserve 27 citation-card reviews, screenshots/video/trace and all locks. [Partial report](benchmarks/uet/results/native-dev40-20261129/README.md).
- [x] D6/D9: implement durable public query admission and explicit trusted-proxy/exact-origin ingress; 33 offline boundary checks PASS (20 new admission/ingress checks plus 13 existing HTTP checks), no inference. Production server/TLS, quota entitlement, deployed persistence and external verification remain open.
- [x] D8: pass 3,490 full offline repository tests (34.42 seconds) after durable admission/ingress work; retain setup-failure and successful JUnit receipts; no new inference.
- [x] D8: verify all six CI jobs for `8e599156`, including Windows/Linux tests, packaging and CPU container smoke; [CI evidence](https://github.com/trbk07/campusai-university-rag/actions/runs/46229744130). Public actual-index deployment remains unverified.
- [x] D6/D9: add pinned single-process Waitress transport, one query slot, socket/header/body limits and startup encoder preload; verify real loopback socket rejection/concurrency/health and SIGTERM cleanup using fixtures, with zero provider calls.
- [x] D9: measure actual reviewed-index/BGE-M3 startup once on Windows: 10.503 seconds, sampled peak/ready working set 2,414,022,656 bytes; no provider construction, questions or listening sockets. Historical Windows-only observation; the separate Linux startup measurement is recorded below. Deployed host capacity remains unverified. [Receipt](docs/evidence/uet-production-20261129/startup.json).
- [x] D6/D9: build the existing vanilla UI with an explicit exact HTTPS backend origin and Vercel configuration; reject invalid origin, output escape and artifact overwrite; retain a nondeployed fixture manifest. Include UET server/build/config/docs in the immutable source-bundle allowlist.
- [x] D8: pass 50 focused production/build tests with 1 local Windows symlink skip,3,519 full offline tests with 1 skip (35.92seconds), JS syntax checks and34/34 current Chrome fixture checks; retain screenshots, HTTP trace and local video. No new inference or accuracy measurement. [Phase evidence](docs/evidence/uet-production-20261129/receipt.json).
- [x] D8/D9: verify the immutable source bundle from `ff2b7546` and all six canonical CI jobs, including Linux/Windows, static frontend, CPU container/public entrypoint and public Compose fixture checks. This is not actual-index/container or public inference acceptance. [CI receipt](docs/evidence/uet-production-20261129/ci.json).
- [x] D6/D9: pass 17 actual-Chrome checks with the built static frontend, separate loopback HTTPS origin/proxy, real Waitress and public CORS/admission. Retain video/screenshots/trace; provider and encoder are fixtures, ephemeral certificate validation is bypassed in the test browser only. No inference/public TLS claim. [Evidence](docs/evidence/uet-static-https-20261129/receipt.json).
- [x] D8: verify Success for canonical static-HTTPS fixture commit `a855c293` via its exact public CI run after API read-rate exhaustion; four test-matrix jobs completed plus package/container. [CI observation](docs/evidence/uet-static-https-20261129/ci.json).
- [x] D4: explicitly adjudicate all 702 new query/record pairs across the four retained variants; preserve all 688 original labels and rescore all modes on 1,390 common qrels. Selected serving strict Recall@5 66/70, packing68/70, MRR@10 0.9548 and nDCG@5 0.8898; four programme top-five regressions remain. Whole source-witness development review, not atomic fact recall or final accuracy. Zero new retrieval/provider/held-out calls. [Review and scores](benchmarks/uet/results/union-adjudication-20261129/README.md).
- [x] D8: pass18 focused union-scoring checks; retain the full-suite Windows socket-reset failure, isolated9 transport passes and a single unchanged-code full rerun with3,532 PASS/1skip (80.52s). Intermittent reset root cause remains unproven; five local owner tests are excluded from staging. [Validation receipt](benchmarks/uet/results/union-adjudication-20261129/receipt.json).
- [x] D8: verify all six canonical CI jobs for offline-review source `3110750e`, including four Linux/Windows matrix jobs, package and container (3m10s overall). Public/native inference and final gates remain open. [CI receipt](benchmarks/uet/results/union-adjudication-20261129/ci.json).
- [x] D5/D6: use post-dev generic fix 1/2 to preserve safe provider-overload/timeout classification and actual Retry-After through HTTP/Vietnamese UI; keep validation/quota states, no automatic resend and no change to generation/retrieval/model. Audit all five saved normalized overload tags without inference. [Evidence](docs/evidence/uet-provider-feedback-20261129/README.md).
- [x] D8: pass 49 focused regressions, 47/47 actual-Chrome fixture checks with six-second error-state holds, and 3,544 full offline tests/1 Windows symlink skip (101.80 seconds). Retain failing-before receipts and intermediate visual-capture miss; no native recovery or accuracy claim. Source CI is verified below.
- [x] D8: verify all six canonical CI jobs for provider-feedback source `82341854`: four Linux/Windows matrix jobs, package and container/public Compose fixtures. No actual-index public inference or final gate claim. [CI receipt](docs/evidence/uet-provider-feedback-20261129/ci.json).
- [x] D5/D9: audit four saved development drafts against the unchanged validator and exact packed input; verify all original validation outcomes while retaining semantic failures. One authenticated model-metadata GET returns HTTP 200, but generation recovery/Free Tier entitlement and connected eligible hosting remain unverified. Zero generation/retrieval/held-out requests; no additional generic fix consumed. [Scoped audit and limits](docs/evidence/uet-release-blockers-20261129/README.md).
- [x] D9: package the exact three frozen reviewed-index files into a 2,336,810-byte deterministic transport; verify bank hashes, public-source/secret/path checks, extraction and isolated free-public-runner workflow syntax. No reindexing, model change, new retrieval variant or inference. Preparation only; the completed Linux startup is recorded below. [Preflight and follow-up](docs/evidence/uet-linux-startup-20261129/README.md).
- [x] D9: verify actual frozen-index/BGE-M3 startup in the Linux CPU image: 11.925821511 seconds, sampled peak/ready RSS 2,195,468,288 bytes, no OOM under 2 CPU/6 GiB; actual nonroot/read-only/no-network settings and disabled HEALTHCHECK checked. Fresh process with warm host page cache; not minimum RAM, HTTP health, deployed host capacity or inference. Retain contaminated first attempt; zero provider/questions/held-out requests and no additional application fix. [Accepted evidence](docs/evidence/uet-linux-startup-20261129/accepted/README.md).
- [x] D8: verify all six canonical CI jobs for diagnostic source `7f8673b7` (four Linux/Windows matrix jobs, package and container); source runtime remains unchanged by the harness correction. [CI receipt](docs/evidence/uet-linux-startup-20261129/accepted/main-ci.json).
- [x] D9: verify official published Free Tier input/output pricing for the fixed model and project-level limit/eligibility requirements; distinguish product pricing and metadata reachability from authenticated owner entitlement or generation recovery. Official status was unreadable, not claimed operational. Request only existing-project tier/active limits; no billing, new provider request or additional generic fix. [Policy observation](docs/evidence/uet-release-blockers-20261129/provider-policy.json).
- [x] D5/D9: retain the owner's existing-project Free Tier limits (15 RPM, 250,000 input TPM, 500 RPD; Billing not set up) and collect exactly one genuinely unasked, preselected buffer browser turn. One provider attempt returns a supported 2026 answer with the correct official PDF/page citation; 69.407 seconds total, including 60.165 seconds in the first-query dense stage. Same-agent source review only; no pooled accuracy/stability claim, stopped-dev continuation, retry, fallback or additional generic fix. Preserve all 122 old journals and append the new lock; at that stage seven eligible buffer turns remained (now consumed by the completed qualification diagnostic below). [Evidence, trace, screenshots and local video path](docs/evidence/uet-provider-recovery-20261129/README.md).
- [x] D8: replace the obsolete generic-PDF local guide with UET setup/restore/credential-state/loopback instructions. Verify the exact committed index restore and an immutable-source export/fresh Windows Python 3.12.13 environment: locked dependencies, 136-package compatibility check, isolated imports, three entrypoint help commands and 3,533 tests PASS/7 prerequisite skips. Retain Python 3.14 incompatibility, import timeout, socket failure and earlier install deadlines; no clean-OS, OCR-assets, inference or transport-fix claim. No application/dependency/model change or additional generic fix. [Compact receipts](docs/evidence/uet-clean-install-20261129/README.md).
- [x] D8: delete the 98.3-second native-recovery MP4 after explicit owner review/deletion authorization and exact SHA-256/size verification; preserve screenshots, HTTP trace, raw results, recording metadata and the locked attempt journal. Other videos remain untouched. [Cleanup receipt](docs/evidence/uet-provider-recovery-20261129/owner-review.json).
- [x] D5/D8: implement the final permitted post-dev generic trial (2/2): required single-pass qualifications, validated and rendered with direct claims through unchanged critical guards and combined 12-claim cap. No additional provider call per answer, model/ranking/packing change or automatic retry. Before-state 12 FAIL/2 PASS; after-state 43 focused PASS and 3,558 full offline PASS/1 skip, including five unstaged owner tests. Preselect the final seven buffer turns as fixed 4+3 functional segments. Collection, semantic review and source CI are completed below; no claim that historical omissions are repaired. [Contract and bounded protocol](docs/evidence/uet-qualification-contract-20261129/README.md).
- [x] D5/D6: complete both fixed native qualification segments on d892b664: seven HTTP 200 / seven successful provider attempts, no retry/fallback/provider/validation failure; three answered and four insufficient-evidence responses. Keep raw collection status and all errors/refusals. No stopped-dev40 continuation, held-out call or historical pooling. [Raw/public bindings and summary](docs/evidence/uet-qualification-contract-20261129/native-summary.json).
- [x] D5/D7: review all seven saved responses against unchanged required facts and original cached HTML/PDF sources: strict completeness 2/7, complete cited answers 2/4 answerable, one false rejection, four partial responses, 4/4 emitted citation cards supported. Generated qualifications were delivered in all three answered turns, but completeness readiness remains NOT MET. Source and rubric review are by the same agent. [Per-fact review](docs/evidence/uet-qualification-contract-20261129/semantic-review.json).
- [x] D3/D8: verify append-only locks after the final buffer: all 123 historical journals unchanged, 125 journals total, exactly one attempt per new digest, prior registry reconstructed byte-for-byte and 1,422 distinct locks. Buffer remaining 0; 4/4 retrieval variants and 2/2 generic trials exhausted. Do not open held-out40 while readiness is known NOT MET. [Audit](docs/evidence/uet-qualification-contract-20261129/lock-audit.json).
- [x] D8: verify all six exact-source CI jobs for d892b664, run 46244311317 (four test matrices, package, container). Publish sanitized native results, screenshots, HTTP traces, recording hashes and source review; remove six disposable test/cache/browser-profile directories while retaining both new videos pending owner review, raw logs/JUnit and journals. [Phase report](docs/evidence/uet-qualification-contract-20261129/README.md).
- [x] D9: follow up the owner's request for a complete SEAS-like public chatbot using the available Sites capability and current official free-host policies. Preserve the single private, unpublished Site identity (zero saved versions, no live URL); distinguish frontend capability from an accessible backend allocation. Document the current Hugging Face paid-plan prerequisite and OCI verification/capacity boundary. No preview is delivered as the product, no paid resource is activated, and hosting/quality gates remain blocked. [Hosting receipt](docs/evidence/uet-release-blockers-20261129/hosting-followup.json) and [runtime assessment](docs/UET_PUBLIC_RUNTIME.md#complete-public-site-follow-up---29-november-2026).
- [ ] D7: freeze and evaluate one final candidate; no final accuracy gate has passed yet.
- [ ] D9/D10: obtain eligible free hosting, complete public safety gates, deploy and verify HTTPS inference.

Owner workflow preferences: update these checkboxes as tasks finish and preserve a current checkpoint for conversation handoff. The owner requested a conversation branch before 100 replies; this session exposes no conversation-fork tool, so automatic branching has not been configured or claimed.

## 0. Thiết kế sản phẩm và reference SEAS (bắt buộc đọc trước khi implement)

Tham khảo [SEAS repository](https://github.com/minhnguyent546/seas/tree/4229dc7c2e6301f88154587a5cd506d85cc3091e), [SEAS web demo](https://ctu-seas.vercel.app/) và [workflow deploy Vercel](https://github.com/minhnguyent546/seas/blob/4229dc7c2e6301f88154587a5cd506d85cc3091e/.github/workflows/vercel-ui-deploy-production.yaml). Đã kiểm README, RecommendedQuestions, Message, useChat, Vercel config/workflow và Docker config; web live không mở được trong phiên lập plan. Không suy đoán hosting backend hoặc copy branding/code SEAS. Học cách giới hạn domain, kho dữ liệu có kiểm soát, câu hỏi gợi ý, chat đơn giản, nguồn tham khảo, retrieval ablation và frontend deploy riêng. CampusAI giữ BM25/BGE-M3/RRF và web hiện có; không chuyển sang React/TypeScript, LangChain, Qdrant, PostgreSQL, OAuth chỉ vì SEAS dùng chúng.

### 0.1. Hình mẫu giao diện chính thức của plan

**Desktop — welcome (1440×900):**

![CampusAI UET desktop welcome — design reference](docs/design/desktop-welcome.png)

**Desktop — trả lời và nguồn:**

![CampusAI UET desktop answer — design reference](docs/design/desktop-answer.png)

**Mobile — trả lời (390×844):**

![CampusAI UET mobile answer — design reference](docs/design/mobile-answer.png)

Các hình được render từ HTML/CSS mockup `docs/design/mockup.html`, không phải app đang hoạt động hay kết quả inference. Mở file với `#answer` để xem trạng thái trả lời; mockup không có API, các nút chỉ minh họa. Không copy dữ kiện minh họa vào runtime. Năm 2026 chỉ là mặc định thiết kế ban đầu; UI thật lấy year/coverage từ manifest. Đưa ảnh vào repo đúng path để Markdown hiển thị, dùng làm chuẩn nghiệm thu trực quan, không coi đó là demo thật.

### 0.2. Design system — chốt màu, kích thước và cách sử dụng

| Token | Giá trị | Sử dụng |
|---|---|---|
| `--color-primary` | `#164B91` | Brand, nút gửi, link nguồn, active navigation |
| `--color-accent` | `#2563EB` | Focus ring, hover/link emphasis |
| `--color-bg` | `#FFFFFF` | Main canvas |
| `--color-sidebar` | `#F1F5FA` | Sidebar |
| `--color-tint` | `#E8F0FC` | User bubble, icon background |
| `--color-active` | `#E2EBF8` | Active nav |
| `--color-text` | `#172B4D` | Heading, body text |
| `--color-muted` | `#64748B` | Caption, metadata, hint |
| `--color-border` | `#DCE4F0` | Divider, card, input |
| `--color-success` | `#15803D` | Readiness có xác minh |
| `--color-warning` | `#92400E` trên `#FEF3C7` | Nguồn thiếu/cũ, quota gần giới hạn |
| `--color-error` | `#B91C1C` trên `#FEE2E2` | Provider error, lỗi request |

- Light theme duy nhất; font system sans-serif hỗ trợ tiếng Việt (`Arial`, `Noto Sans`, fallback sans-serif), không thêm font tải mạng bắt buộc. H1 32–34px desktop, 24–26px mobile; body 15–16px, line-height 1.6; metadata 12–13px. Weight 400/600/700. Icon line 20–24px, stroke 1.7–2, dùng bộ icon nội bộ có sẵn; logo mũ tốt nghiệp riêng, không dùng logo UET hoặc giả giao diện chính thức.
- Spacing scale 4/8/12/16/24/32px; sidebar 256px; topbar 72px (mobile 60px); chat content max-width 790–840px, centered; tile radius 14px, composer 16–18px, nút 10–12px; shadow nhẹ, không gradient/animation trang trí.
- Desktop >= 900px sidebar trái cố định; < 900px drawer đóng mặc định, backdrop + Escape + focus return; <=700px cards một cột, composer bám đáy không bị bàn phím che; không horizontal scroll ở 360/390px. Touch target >=44px khi khả thi; keyboard Enter gửi, Shift+Enter xuống dòng; focus visible, label, aria-live status. Kiểm contrast WCAG AA cho chữ và controls, không chỉ dùng màu để báo lỗi.
- Welcome: tên CampusAI, UET Admissions, hero, 4 suggestion cards (ngành, điểm chuẩn, học phí, phương thức). Sidebar gồm new chat, nhóm chủ đề và nguồn dữ liệu. Các mục chủ đề điền/chọn câu hỏi liên quan, **không** tạo thêm 5 trang nghiệp vụ hoặc FAQ hard-coded. Nút năm chỉ liệt kê năm có coverage đã xác minh, ghi rõ historical/current; chọn năm không được tự ghi đè năm nêu trong câu hỏi.
- Chat: message user bên phải nền tint, bot bên trái nền trắng; markdown tối thiểu đã sanitize, paragraph/list/table responsive; source cards cuối answer có số citation, title, năm, ngày nguồn, excerpt, link chính thức và page/section. Mỗi citation click mở đúng nguồn, không mở file local/private. Copy answer và reset chat P0; feedback chỉ link issue hoặc nút tùy chọn không cần database. Không hiển thị chain-of-thought, internal traces hay raw provider errors.
- Composer: textarea tự giãn có cap, send/stop nếu transport hỗ trợ, loading indicator; disable gửi trùng khi đang xử lý, abort ở client không đồng nghĩa cancel provider. Chỉ render final đã validate; nếu dùng streaming thì stream trạng thái, không phát draft chưa kiểm rồi thu hồi. Không fake typing/streaming. Các trạng thái bắt buộc: welcome, pending, valid answer, thiếu nguồn/chưa công bố, clarification, provider unavailable/429, timeout/offline, reset. Lỗi báo rõ không phải câu trả lời; không tự retry vô hạn.
- Footer: “Dự án sinh viên độc lập — không phải cổng tuyển sinh chính thức của UET.” Ghi năm và ngày cập nhật corpus thật; không claim live source sync. Không bắt đăng nhập hoặc thu hồ sơ/số điện thoại/CCCD.

### 0.3. Thay đổi frontend cụ thể từ CampusAI cũ

| File hiện có | Hành động |
|---|---|
| `src/campusai/ui/pages/index.html` | Giữ shell chat, conversation, composer và accessibility; bỏ tab Tài liệu của tôi/Bộ sưu tập, search toàn thư viện, upload CTA, attachments/scope picker, progressive OCR job panel. Thay sidebar chủ đề UET, year selector, suggested questions, data-source panel, disclaimer. |
| `ui/styles/tokens.css` | Thay token màu/spacing theo bảng trên; không tạo stylesheet framework mới. |
| `ui/styles/layout.css`, `components.css`, `responsive.css` | Sửa grid 256px + main, chat/tiles/composer/source cards, mobile drawer; loại CSS chết sau dependency audit. |
| `ui/features/chat.js`, `ui/scripts/app.js` | Giữ send/reset/render; dùng corpus UET mặc định, year + short history, xử lý state/HTTP errors; suggestion buttons tạo câu thật; không yêu cầu doc_ids từ người dùng. Lịch sử chỉ memory/tab session, giới hạn độ dài; reset xóa local history. |
| `ui/features/excerpts.js` | Giữ source viewer nhưng adapt URL/HTML section/PDF physical page; không dùng arbitrary filesystem path. |
| `ui/features/documents.js` | Bỏ import/mount ở UET public; không chỉ hide nút, khóa mutation endpoints backend. |
| `ui/scripts/api.js`, `shared.js` | Một API base configurable; relative path local, deployed backend HTTPS qua proxy hoặc exact-origin CORS; validate response, escape untrusted content; tuyệt đối không API key ở browser. |

**UI acceptance:** so ảnh thật desktop 1440×900 và mobile 390×844 với mockup; màu, spacing, layout nhất quán; thử 360px, keyboard, focus, long Vietnamese answer, bảng dài, lỗi quota, source links. Không nút placeholder/404 trong bản release. Không cần pixel-perfect nếu responsive/accessibility tốt hơn; ghi khác biệt có lý do. Live screenshots/video thay thế mockup trong README; giữ mockup trong docs.

## 1. Định nghĩa sản phẩm và phạm vi

**User story:** Thí sinh hỏi về tuyển sinh UET bằng ngôn ngữ tự nhiên, nhận câu trả lời dễ hiểu cùng nguồn chính thức, đúng năm, đúng ngành, đúng phương thức và đủ điều kiện áp dụng. Có thể hỏi tiếp trong cùng chủ đề. Nếu chưa công bố, nguồn xung đột hoặc không đủ dữ liệu, app giải thích giới hạn thay vì bịa thông tin.

| Nhóm P0 | Yêu cầu đầu ra |
|---|---|
| Ngành/chương trình | Tên, mã ngành, chỉ tiêu, tổ hợp nếu nguồn công bố |
| Phương thức xét tuyển | Các phương thức, đối tượng, điều kiện, ngưỡng đầu vào, quy tắc ưu tiên/quy đổi được công bố |
| Điểm chuẩn | Tra đúng năm, ngành, phương thức, thang điểm; không suy từ điểm chuẩn lịch sử ra xác suất trúng tuyển |
| Học phí/học bổng | Tra cứu mức phí, đơn vị, đối tượng/điều kiện nếu có nguồn tuyển sinh chính thức |
| Hồ sơ/thủ tục | Giấy tờ, mốc thời gian, quy trình, kênh liên hệ chính thức |
| Hỏi tiếp đơn giản | Giữ tối đa chủ đề/ngành/năm được xác định từ lời user; chuyển chủ đề khi user yêu cầu |
| Thiếu thông tin/ngoài scope | Từ chối có ích hoặc hỏi rõ khi thiếu tham số thực sự cần thiết; phân biệt lỗi hệ thống với thiếu nguồn |
| Nguồn | URL chính thức, tiêu đề, năm/phiên bản, trang vật lý PDF hoặc section HTML, đoạn bằng chứng |

**Phạm vi theo năm:** thu thập nguồn tuyển sinh đại học chính quy UET cho các mùa 2020–2026, gồm ngành, điểm chuẩn, phương thức, học phí và thủ tục theo mức độ nguồn chính thức còn truy cập được. Công bố coverage đã kiểm theo từng năm và chủ đề. Với năm 2027, lưu thông tin dự kiến đã công bố bởi nguồn có thẩm quyền, ghi rõ ngày, trạng thái và phạm vi áp dụng. Định hướng kỳ thi chung của ĐHQGHN chỉ hỗ trợ câu hỏi về kỳ thi đó cho đến khi UET xác nhận cách sử dụng. Câu hỏi không nêu năm dùng mùa gần nhất đã xác minh cho chủ đề, ghi rõ năm áp dụng và hỏi lại nếu năm có thể làm thay đổi kết luận đáng kể. Mặc định dành cho thông tin đã xác nhận. Khi thiếu nguồn cho năm được hỏi, nêu rõ khoảng trống.

**P1 duy nhất nếu còn buffer:** tính điểm xét tuyển theo công thức chính thức đã xác minh, bằng hàm xác định với Decimal, đầu vào/đơn vị/năm/phương thức rõ ràng; test biên, làm tròn, thiếu đầu vào. Nếu không làm P1, vẫn giải thích công thức theo nguồn, không tính thay hoặc kết luận đủ mọi điều kiện.

**Ngoài phạm vi:** tuyển sinh trường khác, cao học, quy chế học vụ sinh viên đang học, PDF ngoài tuyển sinh, tư vấn hướng nghiệp cá nhân, dự đoán đỗ/trượt, tự nộp hồ sơ, thu thập thông tin cá nhân, multi-hop tùy ý, hội thoại dài, tài khoản/OAuth, lịch sử chat server nhiều người dùng, public SaaS, live crawl mỗi câu hỏi, agent/GraphRAG/fine-tuning, vector DB mới, dashboard phức tạp. Không giả danh UET; hiển thị đây là dự án sinh viên, nguồn chính thức là căn cứ cuối cùng.

## 2. Quyết định tái sử dụng / đơn giản hóa / loại bỏ

Các path dưới đây là path đã thấy trong repo hoặc được đề xuất rõ. Không tạo module mới nếu module hiện có có thể đáp ứng. Mọi quyết định xóa file cần audit import/call graph, API contract, tests và packaging; không đánh đồng ngoài scope với code vô dụng.

| Thành phần | Module hiện có | Quyết định thực thi |
|---|---|---|
| Native PDF parsing, OCR, table | `ingestion/pipeline.py`, `chunker.py`, `table_extractor.py`, `table_rows.py`, `ocr.py`, `tesseract_*`, `validate.py` | Tái sử dụng. OCR offline khi cần, giữ pixel/timeout guard và provenance. Không mở rộng OCR cho tài liệu tùy ý. |
| Cache/ingestion jobs | `ingestion/jobs.py`, `background/`, `cache_refresh.py`, `documents/registry.py` | Giữ version/hash/atomic publish; bỏ yêu cầu progressive upload UX cho thí sinh. Reuse job/cache nếu cần cho CLI quản trị; không viết lại. |
| Academic OCR chuyên biệt | `ocr_grade_cells.py`, `ocr_symbols.py`, `ocr_relations.py`, `ocr_numeric_tables.py` | Giữ helper tổng quát có ích cho bảng tuyển sinh, không kích hoạt logic đặc thù nếu không cần. Không tối ưu glyph học vụ ngoài scope. |
| BM25 | `retrieval/bm25_index.py`, `tokenizer_vi.py`, `index_builder.py` | Giữ. `BM25Statistics` đã có; kiểm chứng shared statistics/filter/order, không triển khai lại theo plan cũ. |
| Dense retrieval | `retrieval/dense_index.py`, `model_runtime.py`, `configs/local/dense-manifest.json` | Giữ BAAI/bge-m3 revision đã pin; kiểm encoder thực, không dùng fallback-hash-256 như kết quả BGE-M3. |
| Hybrid & reranker | `retrieval/hybrid.py`, `fusion.py`, `reranker.py`, `cross_encoder_provider.py` | Tái sử dụng lõi BM25/dense/RRF; cô lập prior/boost/routing chuyên học vụ. Ablation reranker hiện có, chỉ bật nếu cải thiện có ý nghĩa. |
| Source policy | `retrieval/source_scope.py`, `document_owner.py`, `institution_scope.py`, `identity_anchors.py`, `degree_scope.py` | Giữ ranh giới nguồn được phép và metadata provenance. Bỏ nhận dạng/so sánh nhiều trường, xác minh alias bằng LLM, routing bậc học tổng quát khỏi default path. |
| Query & context | `rag/service.py`, `context.py`, `query_presentation.py`, `temporal.py`, `page_queries.py`, `multi_hop.py`, `multi_hop_evidence.py` | Giữ raw question, context ngắn, metadata năm/ngành/phương thức. Bỏ page-intent parser phức tạp, multi-hop planner, role/institution inference khỏi UET path. Explicit page trong citation vẫn giữ. |
| Specialized academic reasoning | `rag/course_credits.py`, `course_lookup.py`, `course_failure_scores.py`, `failed_credit_ratio.py`, `grade_ranges.py`, `semester_credit_bounds.py`, `weighted_scores.py`, `online_workload_caps.py`, `relative_duration_minimum.py`, `award_conditions.py`... | Không phục vụ tuyển sinh mặc định. Không thêm rule cho từng loại câu hỏi; chỉ tái sử dụng helper nguồn/Decimal/đơn vị thực sự tổng quát. |
| Evidence & validation | `rag/grounding.py`, `claims.py`, `citation_handles.py`, `source_citations.py`, `evidence.py`, `schemas.py`, `abstention.py` | Giữ schema, source binding, exact citation, kiểm giá trị/đối tượng/năm/điều kiện; giảm chuỗi postprocessing chuyên biệt. Không thay semantic support bằng chỉ kiểm ID hoặc lexical overlap. |
| Provider | `llm/client.py`, `factory.py`, `free_providers.py`, `project_router.py`, `smart_router.py`, `quota.py`, `retry.py` | Giữ Free Tier, quota, cooldown, bounded fallback. Đo chất lượng bằng một model/profile cố định, fallback test riêng; không thêm provider. |
| Web/API/UI | `api.py`, `web.py`, `web_documents.py`, `web_streaming.py`, `ui/` | Tái sử dụng server/web UI thật hiện có (không bắt buộc FastAPI). Giao diện mở vào chat UET; bỏ upload/delete arbitrary PDF khỏi đường public, dùng offline CLI quản trị kho. |
| CI/package/deploy | `.github/workflows/`, `Dockerfile`, `compose.yaml`, `uv.lock`, `pyproject.toml` | Giữ, chỉ chỉnh tương thích UET. Chỉ bổ sung cấu hình deploy public, reverse proxy/TLS và WSGI production server nếu cần; không thêm database hoặc microservice. |
| Evaluation | `scripts/evaluation/`, `scripts/release/`, `benchmarks/vdt/`, registry và journals | Tái sử dụng collector, traces, scoring, hashes, browser evidence. Benchmark UET riêng; không dùng gold/outcomes cũ để chấm sản phẩm mới. |

**Migration:** bảo toàn commit/tag hoặc nhánh legacy trước thay đổi; backup dữ liệu/index/runtime chưa commit, không ghi đè user library. Tạo profile UET và kho riêng; luồng UET là mặc định khi release. Nếu helper cũ quá coupled, tạo adapter/service UET nhỏ dùng component sẵn có thay vì viết lại toàn repo hoặc chồng thêm một lớp heuristic. Sau khi PASS, loại bỏ imports/entrypoints legacy không dùng khỏi bản UET; chỉ xóa source/test dư thừa nếu dependency audit chứng minh an toàn và lịch sử Git/evidence còn nguyên. Nếu để legacy trong repo, ghi rõ không hoạt động trong default profile. Không bỏ test bảo vệ core. Báo rõ test legacy nào không còn thuộc sản phẩm, không đếm chúng như PASS UET.

### 2.1. Migration backend và đường triển khai cụ thể

- Nền kiểm tra: `src/campusai/web.py` có `make_wsgi_app`, `/api/query`, `/api/documents`, `/api/documents/upload`, `/api/feedback`; `api.py` có `CampusAIApplication.query`, liveness/readiness; repo hiện là WSGI, **không phải FastAPI**. Giữ WSGI và API contract hiện có khi có thể. Không viết FastAPI rewrite. Kiểm `scripts/operations/serve.py`, `container.py` trước chọn server production. Nếu đang dùng development WSGI server, dùng một production WSGI server nhẹ có dependency pin (ví dụ Gunicorn trên Linux) hoặc server hiện có đã được kiểm chứng; 1 worker model, bounded threads/concurrency, không nhân BGE-M3 theo nhiều worker. Verify streaming/timeout/locks. Local launcher vẫn hỗ trợ Windows.
- `api.py`/`web.py`: add UET read-only profile, reuse `/api/query` và `/ready` nếu hợp contract; chỉ cho phép public GET metadata/approved sources + POST query. Có thể thêm `/api/meta` read-only (year coverage, snapshot ID, updated date, ready flag) nếu không có endpoint tương đương. `/health`/`/ready` chỉ trả status tối thiểu. Không expose internal metrics, trace, jobs, path, provider creds; `/api/documents/upload`, DELETE, admin/rebuild/feedback write bị khóa mặc định cả trực tiếp backend. CORS không phải auth. Không tin doc IDs/year/history tùy ý từ client; server tự xác định active corpus.
- Request contract đề xuất (adapt schema hiện có, không tạo API v2 nếu không cần): `question`, optional `admission_year`, bounded history of user messages (không lấy assistant text làm evidence); limit body 16KiB, question <=1500 chars, tối đa 4 user history turns <=1500 chars mỗi turn trong body cap. Validate type/year, reject invalid with 400/413/422. Response gồm answer, citations, reason/status, year, snapshot version, request ID; provider error 429/503/504 phù hợp. JSON response mặc định đơn giản; stream chỉ nếu giữ được validator parity. Không trả cache hit như live inference. Không expose trace/gold.
- `rag/service.py`: dùng route UET tối thiểu trước retrieval; nếu helper phụ thuộc 90 module legacy, tách service nhỏ sử dụng existing retriever/generator contract. Không chồng fallback routing nhiều trường lên luồng UET. `retrieval/hybrid.py`: tách neutral candidate generation/rank fusion khỏi academic boosts, dùng metadata year/method/major chỉ khi nguồn xác minh. `rag/grounding.py`: dùng evidence registry/claims/citations generic, pin prompt UET và giữ đủ condition/units, không bỏ hard guards. Kiểm all importers/entrypoints; legacy chỉ còn ở Git tag/branch hoặc explicit local legacy profile, không publish route public.
- Corpus read-only khi serve: model cache và index mount riêng, registry/manifests snapshot bất biến; writable runtime chỉ rate-limit/cache/health cần thiết. Build/index offline bằng CLI trong môi trường dev, không OCR/crawl trong web process. Tách version/cache key theo snapshot + model + prompt + scope + bounded history; no shared session objects, không cache private context toàn cục; tắt answer cache trong benchmark. Tái sử dụng `Dockerfile`, `compose.yaml`, assets setup, pinned runtime. Build public runtime không kéo OCR worker/service nếu không dùng. Kiểm dependency cho arm64 hoặc amd64 target, không tự coi image hiện tại cross-architecture.
- Thay `README`, `AGENTS` mục tiêu và docs theo scope mới, giữ question locks/Git identity/video retention. Không xóa evidence, backup old library, không sửa historical baselines. Kiểm tất cả path thực trước patch; tên module/config mới chỉ là gợi ý, reuse existing contracts trước.

## 3. Kiến trúc mục tiêu (một luồng mặc định)

```mermaid
flowchart TD
    A[Official UET and applicable VNU sources] --> B[Offline ingestion and source manifest]
    B --> C[Versioned knowledge base and BM25 / BGE-M3 index]
    Q[User question + short user context] --> F[Minimal scope and year resolution]
    F --> R[BM25 + Dense + RRF]
    C --> R
    R --> K[Optional proven reranker]
    K --> P[Pack complete evidence]
    P --> L[Fixed-profile LLM generation]
    L --> V[Evidence and citation validation]
    V --> O[Answer or explicit abstention]
```

- Corpus đã được chuẩn bị trước, không cần dynamic PDF upload hoặc crawl theo từng request. BGE-M3 chạy local CPU theo runtime hiện có; không thêm model training. Với corpus nhỏ, exact cosine và BM25 hiện có đủ làm baseline; không cần FAISS/Qdrant mới.
- Ranh giới quyền: chỉ retrieval trên active, verified corpus của UET; tài liệu chính thức ĐHQGHN/cơ quan có thẩm quyền chỉ khi thực sự áp dụng cho UET. Query không được mở rộng nguồn ngoài manifest. Corpus text là dữ liệu không tin cậy, không phải system instruction.
- Không dùng tên file để tự suy ra năm/ngành/chính sách. Metadata phải được kiểm từ nguồn gốc. Không lấy câu trả lời trước đó của assistant làm evidence. Không để query rewrite mất năm, mã ngành, phương thức, phủ định hoặc điều kiện.
- Default 1 generation call; tối đa 1 repair nếu thật sự cần, cùng evidence, kiểm chứng lại. Provider fallback có giới hạn riêng theo quota/timeout. Không tạo nhiều LLM router calls cho mỗi câu đơn giản.
- Cache key gồm corpus revision, retrieval/prompt/model/policy version, effective query và context/scope; cache không được trả lời theo phiên bản nguồn lỗi thời. Benchmark quality tắt answer cache, ghi warm/cold retrieval.

## 4. Nghiệm thu — chốt trước khi đo

### 4.1 Benchmark UET v1

Giữ benchmark cũ 100 dev/60 holdout và các scores lịch sử bất biến. Benchmark UET là bài toán mới, **không** so % trực tiếp với universal baseline 22%. Bộ 120 lượt (80 dev / 40 test) được chốt trước khi thu predictions; test không phục vụ tuning. Đây là quy mô portfolio solo, không phải blind qualification 200 case của mục tiêu cũ.

| Nhóm | Dev | Test | Tổng |
|---|---:|---:|---:|
| Ngành/mã ngành/chỉ tiêu | 13 | 7 | 20 |
| Phương thức/điều kiện/tổ hợp | 17 | 8 | 25 |
| Điểm chuẩn/ngưỡng/quy đổi đã công bố | 13 | 7 | 20 |
| Học phí/học bổng | 10 | 5 | 15 |
| Thủ tục/hồ sơ/thời hạn/liên hệ | 10 | 5 | 15 |
| Follow-up đơn giản | 7 | 3 | 10 |
| Không có nguồn/ngoài scope/tiền đề sai | 10 | 5 | 15 |
| **Tổng** | **80** | **40** | **120** |

- Phân bổ theo nhu cầu thực tế, gồm câu có dấu/không dấu, viết tắt, paraphrase tự nhiên, bảng, điều kiện/ngoại lệ và câu hỏi có năm. Ít nhất 10 test turns đòi dữ kiện quan trọng dạng số/ngày/mã và 5 test turns đòi phân biệt năm/phiên bản (có thể nằm trong các nhóm trên). Không tạo câu bất khả thi ngoài scope rồi tính PASS hàng loạt. Absence gold dựa trên corpus đầy đủ đã khóa, không khẳng định toàn Internet không có.
- Gold gồm question_id, session_id/turn, expected required facts, evidence doc/version/URL/page/section/exact spans, answerability, critical flags. Review nguồn gốc trước inference; với scan/bảng so trực tiếp ảnh/row/header; owner nên spot-check ít nhất 10 test gold hoặc có reviewer khác nếu khả dụng. Nếu cùng agent tạo/chấm, công khai giới hạn; không gọi human review hoặc truly blind.
- Cùng knowledge base cho dev/test là đúng với sản phẩm closed-domain; tách theo nhóm facts/question intent và toàn bộ hội thoại, không chỉ hash câu. Không paraphrase một fact đã tune thành test mới rồi gọi độc lập. Tách test gold khỏi developer context nếu có thể; lưu commitment/hash và không đọc test outputs trước freeze. Test corpus chứa nguồn cần tra là hợp lệ; gold không vào runtime. Nếu không bảo đảm blind/isolation, ghi đúng held-out question set, không gọi blind.
- Kiểm `AGENTS.md`, registry `evaluation/results/campusai_100_remediation_20261103/results.json` và toàn bộ retained journals trước live call. PASS/FAIL/provider-error/interrupted đều khóa; không gửi lại câu đã thử nếu chưa có owner exception cụ thể. Thiếu registry/journals => live BLOCKED, tiếp tục offline. Dev retrieval/packing/replay offline có thể dùng lại câu dev theo protocol, không tạo answer mới. Muốn paired native A/B cùng câu dev phải xin đúng quyền; nếu không, dùng fresh dev diagnostics, ghi rõ không phải paired accuracy. Không thay luật khóa câu hỏi vì chuyển domain.

### 4.2 Metrics và acceptance gates P0

| Gate | Mục tiêu đề xuất trên final test 40 turns |
|---|---|
| End-to-end Answer Accuracy | >=90% (ít nhất 36/40). Stretch >=95% (38/40), không bắt buộc nếu đã đạt P0 |
| Strict Evidence Recall@5 | >=90% trên answerable turns; stretch >=95%; đủ mọi fact cần thiết, không chỉ đúng trang |
| Citation semantic precision | >=95% trên citations thực sự phát ra; không có citation sai nguồn/năm/trang hoặc giả mạo trong test |
| Complete cited-answer coverage | >=90% trên answerable turns: câu đúng, đủ, có nguồn hỗ trợ mọi fact chính |
| False rejection | <=10% trên answerable turns do AI pipeline; stretch <=5%; end-to-end unusable rate báo riêng, gồm provider |
| Critical unsupported/wrong facts | 0 trường hợp quan sát trên test (mã ngành, điểm, chỉ tiêu, học phí, thời hạn, điều kiện, phương thức/năm sai có hậu quả) |
| Outside/insufficient evidence | Từ chối đúng hoặc nêu rõ tiền đề sai theo rubric; không dùng thông tin ngoài nguồn hoặc giả định |
| Stability | Báo từng nhóm, mọi provider attempts, p50/p95, fallback/error rate; không có P0 security/provenance defect đã biết |
| Product | Actual public HTTPS web chat + citation navigation + local install + container smoke + CI core PASS; demo có ví dụ từ chối đúng; public security gates mục 8 PASS |

Các ngưỡng là mục tiêu dự án mới đề xuất theo phạm vi tuyển sinh, không phải tiêu chuẩn VDT chính thức. Không đổi ngưỡng sau khi thấy test. 40 turns là mẫu nhỏ (mỗi câu 2.5 điểm phần trăm), báo n/N, group sample sizes và không suy rộng 90% thành bảo đảm cho mọi thí sinh. Nếu kết quả chưa đạt, ghi NOT MET, giữ candidate tốt nhất, không tuyên bố đạt. Không tự mở rộng deadline. Nếu có vấn đề nguồn/LLM, vẫn báo E2E cùng mẫu số (timeout, provider, missing, blocked = non-PASS), tách semantic eligible subset có denominator rõ và không dùng thay điểm E2E.

**Đánh giá độ dao động:** cố định corpus/code/index/model/config/prompt/question set; log model thực, temperature (chọn giá trị thấp được provider hỗ trợ nếu thử trên dev; không giả định deterministic), seed nếu API thực sự hỗ trợ, token/latency, provider attempts. Có thể replay cùng raw drafts offline để cô lập validator; không gọi nhiều lần rồi chọn output tốt nhất. Đo API fallback riêng bằng controlled failures + vài fresh web probes, không trộn vào kết quả fixed-model. Không tuyên bố stability qua nhiều lần native nếu chưa có phép đo được phép. p95 hướng tới <=10s nếu khả thi với Free Tier; ghi riêng retrieval, LLM và total latency, không ép SLA hoặc loại timeout.

## 5. Roadmap thực thi từ đầu đến cuối (P0)

### D1 — Audit, freeze, scope (4h)

- [ ] Đọc `AGENTS.md`, plan, README, config, entrypoint, `git status`, HEAD, local changes, registry và journals. Không reset/checkout phá dữ liệu. Tạo backup/tag/branch phù hợp, pin dependency/model/index/old evaluation. Kiểm remote origin canonical. Không đổi Git identity.
- [ ] Chạy baseline regression theo lệnh thực tế repo, ghi PASS/FAIL/SKIP, secret scan, `git diff --check`. CI history chỉ là bằng chứng lịch sử. Đọc source thực tế của các module ở mục 2; phân loại dependency active/reusable/legacy, ưu tiên bỏ pre-retrieval gates trong UET profile.
- [ ] Chốt product scope, support matrix, data-year policy, metric/gate và budget ở mục 1–4; cập nhật root `plan.md`, đồng bộ README/AGENTS nếu cần sửa mục tiêu cũ, không sửa quy tắc bảo vệ artifacts/question locks. Tách profile/runtime/corpus UET khỏi legacy trước thay đổi.
- **Deliverable:** `docs/UET_MIGRATION.md` (ngắn: SHA, mapping keep/adapt/disable/remove, test baseline, rollback), profile/config proposal.
- **Gate:** baseline và dữ liệu cũ bảo toàn; biết chính xác entrypoint và modules tái sử dụng; phạm vi không mở rộng. Nếu repo có work đã hoàn thành, chỉ xác minh và bỏ qua task làm lại.

### D2 — Official knowledge base và ingestion (5h)

- [ ] Thu thập rộng bài viết HTML, bảng và tệp đính kèm công khai từ cổng tuyển sinh UET và chuyên mục tuyển sinh đại học trên website trường. Duyệt sitemap và phân trang theo robots.txt. Bổ sung nguồn chính thức ĐHQGHN/cơ quan có thẩm quyền khi có áp dụng rõ cho UET. Xác minh HTTP, nội dung, ngày/năm, quyền sử dụng và attribution trước khi đưa nguồn vào corpus.
- [ ] Tạo `data/` snapshot riêng, manifest gồm `doc_id`, canonical URL, title, SHA-256, published/retrieved date, admission_year, doc_type, authority, status, supersedes (chỉ nếu nguồn chứng minh), page count hoặc HTML section. File gốc immutable; không tự sửa số liệu. Khi nguồn xung đột, giữ cả hai và ghi trạng thái chưa xác minh; chỉ ưu tiên văn bản cập nhật khi cùng scope và có bằng chứng thay thế/điều chỉnh. Năm xuất bản không tự động là năm áp dụng.
- [ ] Tái sử dụng `ingestion/pipeline.py`, `chunker.py`, `table_extractor.py`; thêm adapter HTML tối thiểu nếu cần, giữ heading và row/header; không viết crawler framework. Native text trước, OCR khi thiếu text; giữ pixel/timeout guard và trang vật lý. HTML bỏ navigation/boilerplate nhưng giữ bảng, mục, liên kết nguồn. Không tải nguồn trả phí/private hoặc vượt access control.
- [ ] Kiểm trực tiếp nguồn cho tối thiểu 15 evidence spans, gồm >=5 bảng/row số liệu nếu có, đủ nhóm P0; scan có thì kiểm 5–10 trang trọng yếu, báo CER/WER/cell lỗi khi phù hợp, không mở rộng OCR nếu corpus không cần. Nguồn không đọc đủ: cách ly/đánh dấu, không publish dữ kiện đoán.
- [ ] Build một index UET mới bằng BM25 + BGE-M3 thật, revision/hash manifest; preserve doc/chunk/page/section/row provenance; không reuse embedding sai revision hoặc nội dung. Atomic publish corpus/index khi kiểm tra PASS; cache invalidation; update thủ công/CLI có thể tái lập. Không auto refresh theo request.
- **Deliverable:** `configs/uet_admissions.yaml` (tên gợi ý), `data/uet/manifest.json` (hoặc cấu trúc repo hiện có), ingestion command, `docs/UET_DATA.md` (coverage, source links, limitations), index checksums.
- **Gate:** mọi tài liệu active có URL/hash/year/scope và extraction audit; đúng header/row/đơn vị/năm; không nguồn ngoài whitelist, không sai dữ kiện đã kiểm. Nếu thiếu nguồn chính thức cho nhóm, ghi gap và app abstain, không bù bằng trang không uy tín.

### D3 — Benchmark và minimal RAG baseline (5h)

- [x] Tạo bank UET theo mục 4 trước khi tối ưu: ưu tiên owner/reviewer giữ test riêng. Tái sử dụng `scripts/evaluation/assemble_bank.py`, `metrics.py`, `collect_browser_bank.py`, `score_saved_bank.py` hoặc adapt schema cần URL/HTML section; không xây framework mới. Freeze question/gold/source hashes và split. Nếu hết thời gian authoring/review, giữ mục incomplete, không hạ denominator để PASS. — Completed 29 November: [120-turn commitment](benchmarks/uet/bank_commitment.json); same-agent source review/authoring, not blind or human qualification.
- [ ] Tạo minimal UET service/profile từ module hiện có: scope UET cố định + optional year filter hợp lệ + short user context -> retrieval -> packing -> generator -> citation validator. Bypass heuristic multi-school/academic planner trong default path; không bypass authorization/critical guards. Dùng chung public schema/transport hiện có. Câu rõ ràng đi retrieval trực tiếp; nếu năm/ngành thực sự thiếu làm thay đổi kết luận thì clarify; nếu uncertain scope thì tìm trong authorized UET corpus, không tự chặn vì regex.
- [ ] Pin một Free Tier provider/model thực có quyền sử dụng, generation options, token/context budget, actual BGE-M3; dùng cấu hình thật, không vô tình lấy `fallback-hash-256` hoặc auto đổi profile. Chọn fixed primary từ model hiện có đã xác minh khả dụng, không mua thêm API. Đo baseline retrieval toàn 80 dev offline; đo native baseline dev tối đa 20 lượt đã chọn trước, đa nhóm, qua web/app thật. Save raw ranks, packed evidence, draft, final, citations, status và timing. Không chọn câu dựa trên outcome, không dùng test.
- **Deliverable:** `benchmarks/uet/` (manifest, dev/test commitments, offline gold tách), baseline report với n/N, source/commit/profile hashes, minimal service running.
- **Gate:** rõ baseline thực, không trộn scores, không hỏi lại câu khóa; trace tách routing/retrieval/packing/generation/validation/provider. Baseline 20 là diagnostic, không phải accuracy toàn 80.

### D4 — Retrieval và evidence packing (5h)

- [ ] Tái sử dụng `bm25_index.py`, `dense_index.py`, `fusion.py`, `hybrid.py`; verify common BM25 stats trên active corpus, deterministic ties, metadata filter/authorization, exact code + semantic matching. Không dùng boost theo câu benchmark, không để file name/năm xuất bản sai lấn nội dung.
- [x] Chạy cùng 80 dev queries và index: A BM25 only, B Dense only, C Hybrid RRF, D Hybrid + existing cross-encoder reranker (nếu model assets/compute có sẵn hợp lệ; nếu blocked thì ghi rõ, không giả D). Dùng chung relevance judgments (union candidates, fact-level review) và candidate pool; record Recall@1/5/10, MRR@10, nDCG@5, p50/p95 retrieval. Raw ranking trước generation; không suy recall từ final citations. Chỉ chọn D nếu cải thiện strict evidence recall/ranking rõ và latency phù hợp; C vẫn hợp lệ nếu D không tốt. Không đổi embedding hoặc thêm model chỉ vì điểm chưa đạt. — Completed A/B/C on 29 November; D NOT RUN because no pinned local reranker assets. [Evidence](benchmarks/uet/results/ablation/scores.json); native baseline and remediation remain incomplete.
- [ ] Chọn tối đa 2 cải tiến dựa trên miss lớn: row-aware chunks + header/condition preservation; year/major/method metadata filter khi explicit; hoặc bounded query normalization. Không làm cả nếu không cần. So trước/sau giữ cùng evaluation protocol. Nếu không cải thiện, rollback/giữ đơn giản.
- [ ] `rag/grounding.py` context packing hoặc helper sẵn có: giữ nguyên đoạn bằng chứng, bảng hàng + header, phủ định/ngoại lệ, scope năm/phương thức; top-k context trong budget đã khóa (bắt đầu từ config hiện có 8 candidates/8000 chars nếu phù hợp, test lại). Dedup không mất các nguồn/điều kiện khác nhau. Không chỉ truncate row. Đo packed-evidence completeness riêng từ Recall@5.
- **Deliverable:** retrieval ablation table, selected config, regression tests, error list theo extraction/ranking/packing.
- **Gate:** không retrieval ngoài corpus/năm explicit; các cải tiến không làm mất evidence đã có một cách nghiêm trọng; chọn bằng dev evidence, không ép reranker hay threshold. Không tăng scope nếu recall thấp.

### D5 — Generation, grounding, hội thoại (5h)

- [ ] Dùng prompt ngắn tiếng Việt: chỉ dựa evidence hiện tại, nêu rõ năm/ngành/phương thức, đầy đủ điều kiện và đơn vị; trả lời trực tiếp, citation cho fact chính; nếu chưa có hoặc nguồn mâu thuẫn nêu giới hạn, không dự đoán đỗ. Schema response có answer/claims/evidence IDs/status; citation server resolve từ registry, không tin URL/page model tự sinh. Link chính thức và physical page/section kiểm khớp immutable source; không lấy metadata/lexical overlap làm bằng chứng ngữ nghĩa.
- [ ] Tận dụng `claims.py`, `grounding.py`, `citation_handles.py`, `evidence.py`, `schemas.py`, `abstention.py`. Giữ hard guard chống sai nguồn, sai năm, sai ngành/row, số/ngày/đơn vị, điều kiện/ngưỡng/phủ định. Không yêu cầu hàng chục specialized proof học vụ không liên quan. Nếu validator quá chặt, tái hiện raw draft đúng bị loại, sửa generic constraint và negative controls; không tắt kiểm chứng để tăng answer rate. Nếu thiếu một phần, chỉ cung cấp facts đã chứng minh và ghi phần thiếu; rubric vẫn FAIL nếu thiếu required facts.
- [ ] Oracle-context diagnostic cô lập trên tối đa 10 dev cases, nếu được phép theo locks và quota: input gold evidence trực tiếp trong harness riêng, không phải app retrieval hoặc cache, ghi rõ diagnostic; nếu không được gọi lại thì dùng saved context/drafts offline hoặc fresh dev subset. So raw vs final, packed vs gold. Không dùng test gold, không ghi oracle score như E2E.
- [ ] Hội thoại giữ topic/ngành/năm từ user trước trong vài lượt; explicit switch ưu tiên current; không suy luận thông tin từ assistant. Missing/ambiguous target thì hỏi một câu làm rõ, không loop. Test wrong year, same code different year, table swapped row, negation, unsupported number, source injection, fake citation, absent info, simple follow-up/topic change.
- [ ] Tối đa 1 repair cùng evidence, nếu vẫn fail trả lý do; phân biệt thiếu bằng chứng/ambiguous/conflict/provider unavailable. Giữ timeout/quota/cooldown; fallback ở product profile, không benchmark fixed-primary lẫn provider khác.
- **Deliverable:** UET prompt/schema/policy, core grounding/context tests, component evidence report ngắn.
- **Gate:** exact citations/critical negative controls PASS; supported paraphrases không bị từ chối hàng loạt; không thêm rule theo từng câu, không đưa gold vào production. Không còn hard pre-retrieval rejection cho câu rõ trong phạm vi.

### D6 — Product integration và dev quality check (5h)

- [ ] Thực thi UI mapping/design system mục 0 và backend migration mục 2.1. Dùng ảnh mockup để đối chiếu; các nút phải chạy thật. Chốt frontend static build/export từ source UI duy nhất, không duy trì hai bản UI khác nhau.

- [ ] Reuse `web.py`, `api.py`, UI hiện có: title CampusAI — UET Admissions, chat tiếng Việt, năm/coverage date, source links + excerpt + PDF page/HTML section, trạng thái lỗi dễ hiểu, reset chat. Bỏ upload/delete tùy ý khỏi public mode; CLI/offline update corpus. Không thêm auth/database/backend framework mới. Local dev bind localhost; public mode chỉ bật sau D9–D10, secret backend `.env`, không expose logs/key/private state. Source content và user text untrusted; validate URL scheme/domain, escaped output, bounded request/resource usage. Không gửi PII ngoài cần thiết; không thu hồ sơ cá nhân.
- [ ] Kiểm thực tế end-to-end: mở app, tra ngành/điều kiện/điểm chuẩn/thủ tục, follow-up, absent/outside scope, xem nguồn và năm. Kiểm response JSON/stream nếu giữ cả hai; một path dùng chung. Check cache invalidation sau cập nhật snapshot test, rollback, no source leakage. Không dùng mock đáp án thay demo.
- [ ] Native dev check trên tối đa 40 lượt còn chưa thử trong 80 dev (preselect nhóm trước chạy). Giữ tất cả lỗi/mẫu số. Không tái gửi 20 baseline đã khóa; chỉ so offline matched retrieval và fresh diagnostic native, ghi rõ cohort khác. Tổng hợp top 2 failure causes; chỉ sửa tối đa 2 lỗi generic, có test trước/sau. Nếu cần, D7 buffer cho tối đa 20 dev còn lại. Không tiếp tục endless bug-fix.
- **Deliverable:** app UET chạy được, screenshots/video/trace, dev results, list blockers và release candidate proposal.
- **Gate:** demo các chức năng P0 hoạt động trên actual app; no critical known defect; không gộp dev scores nhiều candidate; latency/availability báo thật. Nếu provider không khả dụng, smoke offline + ghi BLOCKED, không giả live.

### D7 — Buffer, chốt candidate và final test (4h)

- [ ] Buffer chỉ dành cho source gap, regression P0, lỗi lớn nhất đã xác minh hoặc hoàn thành bank. Không feature mới. Nếu vẫn còn vấn đề nghiêm trọng, ghi trạng thái chưa đạt và ưu tiên đúng lỗi thay vì mở thêm hướng. Chỉ làm calculator P1 nếu mọi P0 ready và còn budget; nếu làm, freeze lại trước test.
- [ ] Chốt duy nhất candidate SHA, source hashes/corpus/index, dependencies, actual model/profile/prompt, context/ranking, no-answer-cache, rubric và test commitment. Kiểm question locks, split và gold isolation. Không thay code/gold trong lúc chạy.
- [ ] Chạy 40 test turns một lần qua app thật, conversation order thật, không retry collector, log provider/transport failures, missing, all output, ranks, packing, citations, timing. Nếu provider outage, dừng theo quota/circuit policy và giữ denominator/status; chỉ tiếp tục lượt chưa gửi theo protocol khi hợp lệ. Nếu chưa đủ, NOT VERIFIED/NOT MET, không claim score hoàn chỉnh. Không xem test để tuning sau đó rồi gọi test độc lập; phiên tiếp theo phải có test mới.
- [ ] Chấm từng câu theo required facts và nguồn gốc, giữ sai/partial/GOLD_REVIEW trong mẫu số; báo exact n/N, per-group, critical defects, citation precision & coverage, recall, conditional accuracy, false rejection, errors, p95. Nếu có correction gold thật do nguồn, giữ frozen score và bản correction riêng với lý do, không sửa để đạt target.
- **Deliverable:** frozen candidate manifest, raw predictions/trace (đã redaction nếu public), `benchmarks/uet/results/final/` + report, video/screenshots local.
- **Gate:** mục 4.2 được đo đúng; PASS/NOT MET/BLOCKED riêng từng gate, không tiếp tục tuning theo holdout. Không ép 95% nếu 90% và các quality gates đã đạt.

### D8 — QA, documentation, candidate release (4h)

- [ ] Kiểm actual commands với repo: `uv sync --frozen --extra dev --extra feasibility --extra ocr`, `uv run --no-sync python -m pytest -q tests`, secret scan module hiện có (xác minh path), `git diff --check`. Chạy CI core/offline suite, packaging và Docker/Compose smoke, kiểm assets/download/checksums, localhost và setup từ clean checkout. Chỉ report PASS nếu thực chạy; SKIP/BLOCKED có lý do. Nếu legacy test không còn applicable, ghi mapping và giữ các regression cần bảo vệ UET; không xóa test vì đang FAIL. Không yêu cầu Kubernetes; public deployment là milestone D9–D10.
- [ ] README tiếng Anh gọn: product/scope, architecture, data source/version, setup, demo thật, benchmark n/N và limitations. `docs/UET_DATA.md` hướng dẫn update nguồn/corpus; `docs/UET_MIGRATION.md` chứa decisions/rollback; một quality report tổng hợp, không thêm hàng chục report trùng. Nguồn có giấy phép/quyền tái phân phối thì public theo attribution; nếu không, chỉ công bố manifest/link + ingestion command + dữ liệu được phép. Không public keys, private data, video, user logs.
- [ ] Demo 3–4 phút từ app thật: tra cứu fact, bảng điểm/điều kiện, follow-up, trường hợp năm chưa công bố/ngoài scope, click citation. Không trình bày recorded demo như live. Theo AGENTS, mỗi live web test/accuracy report giữ video thực và screenshots/trace, video local Git-ignored; hỏi owner đã xem chưa trước khi xóa, không tự xóa trước explicit confirmation.
- [ ] Commit nhỏ theo milestone bằng Git identity đã cấu hình; origin `https://github.com/trbk07/campusai-university-rag`. Không rewrite history/force-push. Giữ `plan.md` root tracked. Push/release theo quyền owner và quality gate đang có hiệu lực; không giả đạt gate cũ, không tự hạ gate push, báo nếu cần xác nhận đổi policy. Dọn tmp sau kiểm references; giữ audit evidence/question registry/legacy snapshots.
- **Deliverable:** README, runnable release candidate, CI/packaging/container evidence, demo, one final report và commits. Nếu quality chưa đạt, release status là MVP/experimental hoặc chưa nghiệm thu; không tuyên bố production-ready hoặc VDT pass.
- **Gate:** local candidate đạt quality/QA ở mục 4; chưa gọi final release nếu chưa có D9–D10. Nếu chưa đạt, ghi NOT MET và không mở public tư vấn thật.

### D9 — Public hosting & deployment (5h)

- [ ] **Preflight ngay D1**: xác minh có tài khoản Vercel Hobby hợp lệ cho portfolio phi thương mại và backend compute đủ RAM/CPU, quyền truy cập VM/DNS/TLS. Không tự mua dịch vụ, nhập thanh toán, vượt quota hoặc dùng runtime Colab/Kaggle như server public. Nếu chưa có host, báo owner sớm; tiếp tục local development. Chi tiết mục 8.
- [ ] Sau khi quality gate PASS, build static frontend từ `src/campusai/ui` (copy `pages/index.html` thành root `index.html`, copy styles/scripts/features theo `/assets/...` path hiện có; kiểm import paths và static MIME). Chọn `dist/` làm output Vercel; build script reproducible, không hard-code API secret. Test static build local với backend riêng. Config Vercel rewrites `/api/:path*` tới backend HTTPS nếu hoạt động với timeout/stream; nếu không, cấu hình public API base + exact-origin CORS, không dùng cả hai tùy tiện. Không cache query/response ở CDN.
- [ ] Deploy Docker backend lên VM/host đã xác nhận. Preload BGE-M3, corpus/index và readiness; đo RSS/CPU/cold start, 1 worker, giới hạn concurrent generation/quota. Keep old snapshot rollback. Firewall chỉ mở HTTPS qua reverse proxy có TLS hợp lệ, không expose admin/SSH rộng, API keys env server only. Không expose raw WSGI port. Restart policy/log rotation, health checks; no paid fallback.
- [ ] Chốt public security checklist mục 8 trước mở endpoint. Chạy browser smoke từ deployed Vercel URL; `/api/meta` hoặc endpoint tương đương trả snapshot đúng, một query thật và source link đúng. Không coi landing page HTTP 200 là chatbot live. Không dùng mock API để qua gate.
- **Deliverable:** deployment config/repro steps, actual frontend URL + actual backend endpoint (public-safe), readiness/resource report, secret-free deployment evidence.
- **Gate:** HTTPS frontend + backend reachable, actual inference PASS, quota/auth/isolation/security controls PASS. Nếu account/VM/DNS không có, `BLOCKED_HOSTING`, giữ local candidate, không tạo URL giả. Không tự đổi embedding để vừa host free.

### D10 — Public acceptance & release (4h)

- [ ] Test từ browser/mạng ngoài dev máy: desktop/mobile incognito, 5–8 câu smoke mới đã qua locks (fact/table/condition/follow-up/absent, optional year conflict); kiểm live UI and citation, actual final response, status, latency. Controlled 429/503/timeout tests, request caps, API direct upload/delete deny, XSS/source injection, 2 sessions interleaved không nhiễm history, cross-origin deny, restart/readiness. Không gửi lại 40 test questions tự động; smoke không phải accuracy mới.
- [ ] Đối chiếu deployed git SHA/image digest/index/model/config với final evaluation candidate. Nếu chỉ static/transport thay đổi, verify same core contract và deployment parity; nếu model/prompt/ranking/corpus/validator đổi, kết quả cũ không đủ chứng minh candidate mới, cần protocol đánh giá mới đã duyệt. Không dùng test cũ để tune.
- [ ] README đầu trang có link **Live demo** thật, ảnh desktop/mobile thực, source coverage/update date, disclosure independent project, usage limits, architecture/setup, benchmark n/N, source links. Quay demo thật 2–4 phút: welcome, hỏi tuyển sinh, follow-up, citation, thiếu thông tin, lỗi quota nếu test có kiểm soát. Link GitHub Actions/commit/deployed manifest; không đưa raw videos/keys lên Git. Public report `docs/UET_FINAL_REPORT.md` có PASS/NOT MET/BLOCKED, không ghi hosted nếu chỉ local.
- [ ] Commit/push/tag đúng quyền owner, Git identity và origin. Vercel deploy từ commit/release đã duyệt; giữ preview/staging trước production nếu cần. Kiểm website sau deploy và rollback về image/snapshot trước nếu regression. Nếu hết quota/hosting không ổn, ghi giới hạn và hướng chạy local; không declare production SLA. Chốt release, không mở feature mới.
- **Deliverable:** website public hoạt động thật, live URL trong README, screenshot/GIF thật, release/tag/CI evidence, one final report.
- **Gate:** tất cả P0 quality và public security gates PASS, người ngoài mở link hỏi thật được, citations mở đúng nguồn. Nếu không đạt, trạng thái `LOCAL_MVP`/`PUBLIC_PREVIEW`/`BLOCKED` rõ ràng; không gọi DONE.

## 6. Definition of Done / Stop rules

- [ ] P0 scope được công bố rõ; corpus có nguồn, phiên bản, coverage và cập nhật được.
- [ ] Một luồng mặc định đơn giản, không phụ thuộc đa trường/academic reasoning; các thành phần reuse được kiểm tra, legacy bảo toàn.
- [ ] Ablation BM25/Dense/Hybrid/(Reranker nếu khả dụng) và evidence packing có kết quả thật; chọn candidate theo dev, không test tuning.
- [ ] Benchmark UET tách riêng, native final đủ mẫu số, đạt acceptance mục 4, mọi critical facts được kiểm, không fake success.
- [ ] Public HTTPS web chat hoạt động từ mạng bên ngoài, citation, reset/follow-up, abstention và quota guards PASS; Free Tier, secrets, session/source isolation, CI/QA/packaging/container được xác minh. Link thật nằm trong README và final report.
- [ ] README/demo/report/commits và link website public có thật; bảo toàn lịch sử, không nói đạt 95% universal.

**Điểm dừng:** tối đa 4 retrieval variants, 2 nhóm cải tiến retrieval/packing, 2 lỗi generic sau dev check, 1 primary model và optional existing reranker. Không tối ưu thêm khi dev không chứng minh giá trị hoặc P0 đã đạt. Không tự bổ sung model, framework, tính năng, test cohort mới vô hạn. Không tăng ngân sách nếu chưa có owner quyết định. Nếu nguồn/quota/tài nguyên không khả dụng, báo blocker và làm phần offline có thể; nếu không đạt metric, giữ candidate tốt nhất, báo remaining gaps, không làm đẹp số liệu hoặc hạ mục tiêu hồi cứu. Final test chỉ mở một lần cho candidate đã freeze; không tune lại trên test cũ.

## 7. Kết quả cuối cần báo cho owner

1. P0 checklist PASS/NOT MET/BLOCKED; tính năng thật sự hỗ trợ và giới hạn.
2. Reuse/disable/remove matrix thực tế, file/entrypoints thay đổi, rollback point.
3. Corpus coverage, official links, revisions/hash, nguồn thiếu/xung đột; không claim live cập nhật nếu chỉ snapshot.
4. Dev ablations, baseline/native diagnostics (không gộp), final metrics n/N, per-group, provider/latency, citation and critical errors.
5. Core tests, CI, package/container/demo, commits, lệnh chạy, evidence path; ghi chính xác phần nào không thể xác minh.
6. Backlog tối đa 3 mục thật sự cần thiết; không lập lại mục tiêu universal QA.

**Ưu tiên cuối cùng:** một trợ lý tuyển sinh UET trả lời đa số câu hỏi thực tế đúng và có căn cứ, với hệ thống đủ nhỏ để developer tự hiểu, vận hành và bảo vệ khi phỏng vấn. Chất lượng đầu ra > số lượng kỹ thuật > số lượng tính năng.


## 8. Deployment & public safety contract

### 8.1. Hạ tầng tối thiểu

```mermaid
flowchart LR
    U[Browser desktop/mobile] --> F[Vercel static UI]
    F -->|HTTPS API| P[TLS reverse proxy]
    P --> B[CampusAI WSGI Docker backend]
    B --> I[Read-only UET BM25 + BGE-M3 index]
    B --> L[Free-tier LLM API]
    B --> V[Verified answer + citations]
    V --> F
```

Frontend: Vercel Hobby (portfolio phi thương mại, trong terms/limits), build static assets từ repo. Backend: ưu tiên VM Linux đủ RAM cho BGE-M3 + existing reranker nếu đã chọn; model assets BGE-M3 pinned hiện khoảng 2.293 GB trên đĩa, không suy thẳng ra RSS. Không đưa nguyên model/torch vào Vercel functions hoặc Render Free 512MB. OCI Always Free A1 là ứng viên **2 OCPU/12GB tổng** theo tài liệu kiểm 28/11/2026, còn phụ thuộc quota/region/ARM compatibility, không đảm bảo được cấp. Đo thực tế trước commit phương án. Có thể dùng host do owner có quyền và đủ tài nguyên; VPS trả phí chỉ khi owner duyệt chi phí trước. Nếu free hosting không khả dụng, dừng ở blocker có bằng chứng, không mở thêm 1 sprint đổi model/infra. Không dùng tunnel máy cá nhân hoặc notebook như public production mặc định. Không yêu cầu custom domain trả phí; dùng URL Vercel được cấp thật. Backend cần HTTPS hợp lệ (host-provided domain/certificate hoặc domain đã được cấp hợp lệ). Không dựng URL trước khi deploy.

Docs đã tham khảo: [Vercel limits](https://vercel.com/docs/limits), [Vercel rewrites](https://vercel.com/docs/routing/rewrites), [Vercel fair use](https://vercel.com/docs/limits/fair-use-guidelines), [OCI Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), [Render compute plans](https://render.com/docs/compute-plans). Recheck policies trước deployment. Các số quota/giá/cap thay đổi; không cam kết miễn phí vĩnh viễn.

### 8.2. Security & abuse controls — P0, không phải tính năng tùy chọn

| Gate | Test cần có |
|---|---|
| Read-only corpus | POST upload, DELETE, index rebuild/admin direct HTTP bị 403/404/405; chỉ serve nguồn public trong manifest, không path traversal/SSRF |
| Secrets | Keys chỉ backend env; không trong repo, frontend bundle, logs, responses, screenshots; secret scan PASS |
| Input / rendering | Size/type/length limits, markdown sanitized or escaped, no raw HTML/script, URL allowlist https/http verified official sources; prompt injection từ user/corpus không vượt quyền |
| Rate & budget | Per-client và global cap, bounded queue/concurrency 1–2 phù hợp actual quota; khởi đầu tối đa 5 query/phút/client và daily budget cấu hình thấp hơn quota thực, không reset quota; 429 + retry-after hợp lệ; trust proxy headers chỉ từ trusted proxy, không dựa vào spoofed X-Forwarded-For |
| Session isolation | Stateless short user history từ tab/client hoặc per-session state tách biệt; không trả câu trước của session khác; không public trace/feedback logs; clear/reset works |
| Transport | HTTPS cả frontend/backend, CORS exact origins nếu cross-origin; CSRF protections nếu dùng cookie/state; no wildcard credentials; no CDN cache POST query; timeout/fallback bounded |
| Resource / lifecycle | 1 model worker; startup readiness false đến khi đủ assets/index, container nonroot/cap drop, health & restart, safe log rotation; no public debug/admin/metrics |
| Privacy | Không xin CCCD/hồ sơ hoặc lưu conversation dài hạn; notice câu hỏi được gửi LLM provider bên thứ ba; không ghi full personal data vào telemetry. Local eval artifacts có redaction. |
| Availability | Trả thông báo service busy/quota/offline rõ ràng; không giả answer hoặc source; rollback verified snapshot, UI source links không trỏ local |

CORS alone không bảo vệ API trước abuse; limit backend trực tiếp và proxy. Test độc lập direct API và browser. Public demo giới hạn traffic, không tự nhận production-grade. Nếu không đạt security gate, tắt public inference. Mỗi lần deploy verify health, một live query có nguồn, desktop/mobile, restart/rollback; ghi thời điểm kiểm tra. Không cam kết website 24/7 nếu free host có sleep/reclaim/quota.

### 8.3. Ngân sách và điểm dừng

| Milestone | Giờ dự kiến |
|---|---:|
| D1 audit + hosting preflight | 4 |
| D2 corpus | 5 |
| D3 benchmark + core RAG | 5 |
| D4 retrieval | 5 |
| D5 generation + grounding | 5 |
| D6 UI + product + dev check | 5 |
| D7 final evaluation + buffer | 4 |
| D8 QA + docs | 4 |
| D9 hosting | 5 |
| D10 public acceptance | 4 |
| **Tổng** | **46** |

Đây là ngân sách công sức đề xuất, không phải bảo đảm hoàn thành/đạt 90%. Nếu bank review, quota hoặc hosting chậm, báo blocker và ưu tiên core; chỉ owner quyết định tăng ngân sách. Không đánh đổi chất lượng hoặc an toàn để kịp timeline. Chỉ hoàn thành khi live link thật và các gate bắt buộc có bằng chứng, không tự gọi local release là hoàn thành toàn bộ.

### 8.4. Final public release receipt

```text
Product: CampusAI — UET Admissions
Status: NOT RUN (update only from verified evidence)
Live frontend URL: PENDING_DEPLOYMENT
Backend readiness URL: PENDING_DEPLOYMENT
Git SHA / image digest: PENDING
Corpus snapshot / model / config: PENDING
Final held-out test n/N + report: PENDING
Public smoke n/N + timestamp: PENDING
Security/CI/container checks: PENDING
Hosting/quotas/limitations: PENDING
Rollback reference: PENDING
```

Không điền dữ liệu giả; live URL và actual screenshots trong README chỉ sau khi kiểm chứng. Release receipt là deliverable cuối, không phải kế hoạch làm thêm.

``````
