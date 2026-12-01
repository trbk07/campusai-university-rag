<p align="center">
  <a href="https://uet-admissions.vercel.app">
    <img src="docs/assets/campusai-sparkle-logo.gif" alt="CampusAI — VNU-UET Admissions Logo" width="360" />
  </a>
</p>

# CampusAI — VNU-UET Undergraduate Admissions Assistant

[![CI](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml)
![Profile](https://img.shields.io/badge/Runtime-Track_B_BM25_Lite-164B91)
![Hosting Cost](https://img.shields.io/badge/Infrastructure-%240_Free_Tier-0A7D4F)
![Accuracy](https://img.shields.io/badge/Post--Upgrade_40--Turn_Cohort-100%25_(40%2F40)-164B91)

> **Independent Student Engineering Project** — An end-to-end, citation-grounded conversational RAG assistant for undergraduate admissions at the **University of Engineering and Technology, VNU Hanoi (VNU-UET)**, engineered to run **strictly on \$0 free-tier infrastructure** with **zero ungrounded hallucinations** and sub-100ms median response latency. *(Dự án sinh viên độc lập — không phải cổng tuyển sinh chính thức của UET.)*

- **Live Web App (`$0` Public Production):** **[https://uet-admissions.vercel.app](https://uet-admissions.vercel.app)** *(Vercel Hobby static UI)*
- **Backend Readiness Probe:** [`https://campusai-uet-admissions-api.onrender.com/ready`](https://campusai-uet-admissions-api.onrender.com/ready) *(Render Free container · `uet-lite-bm25` + `natural_grounded`)*
- **Official Source Domain:** [`https://tuyensinh.uet.vnu.edu.vn/`](https://tuyensinh.uet.vnu.edu.vn/) (`242` reviewed HTML/PDF records across `2020–2026` + provisional `2027` HSA outlook)

---

## Live Interactive Q&A Showcase (Real Browser Session)

Recorded directly in headless Chromium against the local Track B + `gemini-3.5-flash-lite` stack (`0` mocked responses), demonstrating in a single continuous conversation:
1. **Multi-year `Decimal` cutoff comparison** (`2026` vs `2025` Computer Science `CN8`)
2. **Mid-session programme self-correction** (`"nhầm, ý em là Kỹ thuật máy tính, vẫn hai năm đó"` → swaps to `CN2` while preserving `[2026, 2025]`)
3. **Cross-source composite synthesis** (2026 enrolment proof checklist `TT: 1..4` + `Studenthub` submission window + `Phòng Đào tạo` hotline + collapsible `Nguồn tham khảo` drawer)
4. **Universal off-domain guard** (politely states data/domain scope is strictly VNU-UET undergraduate admissions)
5. **Single-source project attribution** (reads author metadata exclusively from `configs/uet_bot_identity.json`)

![CampusAI UET Admissions Live Q&A Showcase](docs/assets/campusai-live-qa-demo.gif)

---

## Engineering Highlights

| Pillar | What Was Built | Measured Evidence |
| :--- | :--- | :--- |
| **1. Zero-Hallucination Grounding** | `uet_grounded.py` enforces 5 deterministic checks (per-clause `[E#]` citation requirement, marker/ID parity, same-row `(programme, year, metric, value)` binding, negation polarity preservation, and missing-scope numeric blocking) + bounded 1-attempt repair and fail-closed HTTP `502` / degraded source-excerpt fallback. | **`0` Critical Misinformation** across `held-out40`, `post_t7_final`, and `post_upgrade_40`; **`100%`** Citation Semantic Precision. |
| **2. Dual-Tier `$0` Throughput Architecture** | Isolated zero-LLM fast path (`_FastPathRateLimiter`, `60 req/min/client`, SHA-256 index-versioned cache + deterministic structured lookup) protects the shared Gemini quota (`12/15 req/min/client`, `15 RPM` global, `300 RPD`) backed by Upstash Redis Lua atomic counters (`daily_quota_counter`, `circuit_breaker_state`). | **`38/40` (`95%`)** queries served at `0` LLM calls in `post_upgrade_40`; median **`85.5 ms`**, `p95 = 843 ms`; Lite container **`41.32 MB` peak RSS** / `29.88 MB` cgroup. |
| **3. Bilingual Conversational NLU** | TF-IDF + char 3/4-gram `SemanticIntentRouter` + corpus-driven entity resolution supports accented/unaccented Vietnamese, typos, shorthand (`CNTT`, `KHMT`, `AI`), English prompts quoting Vietnamese major titles, 1-to-2-word clarification follow-ups, multi-topic decomposition, and universal off-domain/chitchat handling. | **`100%` (`40/40`)** on `post_upgrade_40` across all 7 topic groups; **`0`** lock overlaps across `1,604+` historical digests. |
| **4. Production Hardening & UI UX** | Pre-quota schema/header validation (`400`/`415`/`413` payloads consume **`0`** quota rows), spoof-immune client IP extraction, XSS-safe DOM Markdown/table/chip rendering, collapsible `Nguồn tham khảo (N)` drawers with deep `#page=` PDF excerpt links, mobile `390x844` drawer (`inert` + `Escape`), and reload-persistent retry countdowns. | **`9/9` PASS** unauthenticated live security audit; **`47/47 PASS`** headless Chrome UI contract; **`3,774+` / `381+`** offline automated tests passing. |

---

## System Architecture

```mermaid
flowchart LR
    U["Browser UI (Vercel Hobby)<br/>Vanilla HTML/CSS/XSS-safe DOM"] -->|HTTPS POST /api/query| IG["Public Ingress & Admission<br/>Fast-Path 60 RPM | AI Path 12/15 RPM"]
    IG -->|"Upstash Redis REST KV (0 PII)"| KV[("daily_quota_counter<br/>circuit_breaker_state")]
    IG --> W["uet_web WSGI + SHA-256 Cache<br/>validate_query_request -> try_zero_cost_query"]
    W -->|"Meta / Off-Domain / Direct"| D["SemanticIntentRouter + uet_direct<br/>0 LLM Calls (< 10 ms)"]
    W -->|"Synthesis / Nuanced QA"| R["Track B Retrieval (BM25 + Year/Topic Scope)<br/>242 Reviewed UET Chunks"]
    R --> G["Gemini 3.5 Flash Lite<br/>natural_grounded JSON + 5-Check Validator"]
    G -->|"Verified [E#] + Server Citations"| U
```

---

## Evaluation & Acceptance Gates Progression

Per `AGENTS.md`, the frozen `held-out40` baseline (`db720fb0`, pre-remediation) is preserved **unmodified** and never tuned on or re-run. All post-fix evaluations use **brand-new, lock-verified questions** (`0` collisions against `question_lock_registry` and `159` retained SQLite attempt journals).

### Six Acceptance Gates

| Acceptance Gate | Target | Frozen `held-out40`<br/>(`db720fb0`, `40` q) | `post_t7_final`<br/>(`17f1361d`, `24` q) | Latest `post_upgrade_40`<br/>(Local Upgraded Build, `40` q) |
| :--- | :--- | :--- | :--- | :--- |
| **1. End-to-End Answer Accuracy** | `>= 90%` (`>= 95%` goal) | `34 / 40` (`85.00%` — `NOT_MET`) | **`24 / 24` (`100.00%` — `PASS`)** | **`40 / 40` (`100.00%` — `PASS`)** |
| **2. Strict Evidence Recall@5** *(answerable)* | `>= 90%` | `33 / 35` (`94.29%` — `PASS`) | **`20 / 20` (`100.00%` — `PASS`)** | **`35 / 35` (`100.00%` — `PASS`)** |
| **3. Citation Semantic Precision** | `>= 95%` & `0` hard err | `40 / 40, 0 err` (`100%` — `PASS`) | **`25 / 25, 0 err` (`100%` — `PASS`)** | **`50 / 50, 0 err` (`100%` — `PASS`)** |
| **4. Complete Cited-Answer Coverage** *(answerable)* | `>= 90%` | `31 / 35` (`88.57%` — `NOT_MET`) | **`20 / 20` (`100.00%` — `PASS`)** | **`35 / 35` (`100.00%` — `PASS`)** |
| **5. False Rejection Rate** *(answerable)* | `<= 10%` | `1 / 35` (`2.86%`, +2 `502` — `PASS`) | **`0 / 20` (`0.00%` — `PASS`)** | **`0 / 35` (`0.00%` — `PASS`)** |
| **6. Critical Misinformation** | `== 0` | `0 / 40` (`PASS`) | **`0 / 24` (`PASS`)** | **`0 / 40` (`PASS`)** |

### Breakdown by Seven Question Groups (`post_upgrade_40` — 40 Turns, `2` Gemini Calls, `p50 = 85.5 ms` / `p95 = 843 ms`)

| Group | Turns | E2E Passed | Recall@5 | Cited Coverage | False Rejection | Critical Misinfo |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `programmes` *(codes, 7-digit IDs, quotas, comparisons, EN/VI)* | 7 | **7 / 7 (`100%`)** | 7 / 7 | 7 / 7 | 0 | 0 |
| `methods` *(4 methods, `2.1` source pool, IELTS 6.5/online, national & provincial HSG, HSA `2y + 2027`)* | 8 | **8 / 8 (`100%`)** | 8 / 8 | 8 / 8 | 0 | 0 |
| `scores` *(2021/2025/2026 cutoffs, year comparison, `24/22` thresholds, prediction caveats)* | 7 | **7 / 7 (`100%`)** | 7 / 7 | 7 / 7 | 0 | 0 |
| `tuition_scholarships` *(2026–2027 tiers, programme fees, Decree 179 `18/20` + CN1/CN18)* | 5 | **5 / 5 (`100%`)** | 5 / 5 | 5 / 5 | 0 | 0 |
| `procedures` *(`QHI` code, 15 preferences + portal URL, `Studenthub` proofs, contact hotline)* | 5 | **5 / 5 (`100%`)** | 5 / 5 | 5 / 5 | 0 | 0 |
| `followup` *(correction turn, 2-word clarification, multi-turn tuition follow-up)* | 3 | **3 / 3 (`100%`)** | 3 / 3 | 3 / 3 | 0 | 0 |
| `absence` *(2028 unannounced, GMAT/V-SAT, dorm/grad off-domain, non-existent `CN99`)* | 5 | **5 / 5 (`100%`)** | N/A | N/A | 0 | 0 |

---

## Live Public UI Snapshots (`https://uet-admissions.vercel.app`)

| Desktop (`1440x900`) — Grounded `CN20` Response & Citations | Mobile (`390x844`) — Responsive Follow-up & Citation |
| :---: | :---: |
| ![Live public Desktop UI with grounded CN20 answer and official UET citations](docs/evidence/uet-public-smoke-20261130/desktop-answered.png) | ![Live public Mobile UI (390x844) with grounded CN9 follow-up answer and citation](docs/evidence/uet-public-smoke-20261130/mobile-answered.png) |

---

## Repository Structure

```text
├── configs/                  # Track B BM25 config, free LLM profile, single-source bot identity JSON
├── src/campusai/
│   ├── rag/                  # uet_intent (NLU router), uet_evidence (scoping), uet_direct, uet_grounded, uet_answer
│   ├── retrieval/            # BM25 index, Vietnamese tokenizer, UET metadata filtering
│   ├── deployment/           # Public ingress, DurableQueryAdmission, RemoteKVQuotaStore (Upstash)
│   ├── llm/                  # Provider adapters, quota governor, overload circuit breaker
│   ├── ui/                   # Vanilla HTML/CSS/JS SPA (XSS-safe formatter, collapsible sources drawer)
│   └── uet_web.py            # WSGI handler, schema validator, SHA-256 versioned cache, fast path
├── scripts/
│   ├── operations/           # Track B Lite server & public ingress entrypoints (serve_uet_public.py)
│   ├── evaluation/           # Offline replay (replay_uet_g3.py) & 47-check Chromium UI suite (check_uet_ui.py)
│   └── release/              # Static UI builder (build_uet_frontend.mjs), question-lock & security audits
├── tests/                    # Automated regression, security, grounding, UI contract & quota durability tests
├── docs/                     # Architecture (UET_PUBLIC_RUNTIME.md), data lineage (UET_DATA.md), final reports
└── plan.md                   # Tracked execution roadmap & verified release/post-release audit ledger
```

---

## Local Verification & Quickstart

```powershell
# 1. Install locked dependencies
uv sync --locked --extra dev --extra crawl --extra server

# 2. Run offline regression suites & security scan
uv run --no-sync python -m pytest -q tests
uv run --no-sync python -m scripts.dev.secret_scan

# 3. Verify frontend syntax & static Vercel package
node --check src/campusai/ui/scripts/admissions.js
node scripts/release/build_uet_frontend.mjs --api-origin https://campusai-uet-admissions-api.onrender.com --output build/dist-check

# 4. Run 47-check headless Chromium UI contract harness
uv run --no-sync python -m scripts.evaluation.check_uet_ui --browser "C:\Program Files\Google\Chrome\Application\chrome.exe" --output build/ui-check
```

For full local installation steps, runtime constraints (`Render Free` 512 MB / 15-min sleep, `Upstash` KV setup, `Vercel Hobby`), and historical evaluation artifacts, see [docs/operations/local-install.md](docs/operations/local-install.md), [docs/UET_PUBLIC_RUNTIME.md](docs/UET_PUBLIC_RUNTIME.md), and [docs/UET_FINAL_REPORT.md](docs/UET_FINAL_REPORT.md).

---

**Author:** Trương Bảo Kiên · Student ID `25020207` · Class `K70I-IT4` · Faculty of Information Technology, **VNU-UET** ([github.com/trbk07/campusai-university-rag](https://github.com/trbk07/campusai-university-rag))
