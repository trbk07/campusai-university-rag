<p align="center">
  <a href="https://uet-admissions.vercel.app">
    <img src="docs/assets/campusai-sparkle-logo.gif" alt="CampusAI — VNU-UET Admissions Logo" width="360" />
  </a>
</p>

# CampusAI — VNU-UET Undergraduate Admissions Assistant

[![CI](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml)
![Profile](https://img.shields.io/badge/Runtime-Track_B_BM25_Lite-164B91)

> **Independent Student Engineering Project** — A conversational assistant for undergraduate admissions at the **University of Engineering and Technology, VNU Hanoi (VNU-UET)**. It retrieves official sources for published admissions facts and offers verified lookups for supported tables. *(Dự án sinh viên độc lập — không phải cổng tuyển sinh chính thức của UET.)*

- **Live Web App:** **[CampusAI](https://uet-admissions.vercel.app)** *(Vercel static UI)*
- **Backend Readiness Probe:** [`https://campusai-uet-admissions-api.onrender.com/ready`](https://campusai-uet-admissions-api.onrender.com/ready) *(Render Free container · `uet-lite-bm25` + `natural_grounded`)*
- **Official Source Domain:** [UET admissions](https://tuyensinh.uet.vnu.edu.vn/). The current Lite bundle has 323 reviewed evidence records, including sources from `2020–2026` and provisional `2027` HSA information. [Source coverage and version history](docs/UET_DATA.md).

The public release originally used free-tier hosting. The current post-release candidate `ccbfc4e` passed [full CI](https://github.com/trbk07/campusai-university-rag/actions/runs/48501487390) and the [512 MiB Linux Lite startup and OCI artifact checks](https://github.com/trbk07/campusai-university-rag/actions/runs/48501517218). Independent answer-quality verification, current account headroom and deployed candidate parity are open. [Closeout audit](docs/UET_CLOSEOUT_AUDIT.md).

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
| **Grounding and citations** | Claim-level citation checks, year and programme binding, numeric and polarity checks, bounded repair and a sourced fallback when available. | The historical independent cohorts below report observed critical misinformation and semantic citation precision. The current lexical Dev80 check found complete reviewed evidence in the first five hits for **68/70** answerable turns. |
| **Quota-aware service** | Verified exact lookups and an index-versioned cache can avoid Gemini calls. The public service uses remote atomic quota accounting and circuit-breaker state. | The historical local `post_upgrade_40` recorded **2 model calls for 40 measured turns** and p50 **85.5 ms**. The latest exploratory public 50-turn run observed p50 **6.54 s**, p95 **28.07 s**. Current comparative provider usage remains open. |
| **Conversation and language** | The router resolves Vietnamese spelling variants, English questions with Vietnamese programme names, follow-ups and multiple intents. | Matched offline probes cover HSA revisions, cutoff comparisons and tuition follow-ups. Public exploratory failures included misrouting, context loss and an unsupported curriculum claim. [Regression evidence](docs/UET_CLOSEOUT_AUDIT.md). |
| **UI and release readiness** | Mobile navigation, keyboard-accessible tables, citation excerpts, copy, history and reload-persistent retry state. | `ccbfc4e` passed **3,966** local tests with **18** skipped and four development turns in controlled Chrome. An earlier build passed 62 controlled UI checks. [Current candidate evidence](docs/evidence/uet-closeout-20261210/tested-lite-oci-ccbfc4e.json) · [Earlier UI evidence](docs/evidence/uet-closeout-20261209/offline-ui-retrieval-receipt.json). |

---

## System Architecture

```mermaid
flowchart LR
    U["Browser UI (Vercel Hobby)<br/>Vanilla HTML/CSS/XSS-safe DOM"] -->|HTTPS POST /api/query| IG["Public Ingress & Admission<br/>Fast-Path 60 RPM | AI Path 12/15 RPM"]
    IG -->|"Upstash Redis REST KV (0 PII)"| KV[("daily_quota_counter<br/>circuit_breaker_state")]
    IG --> W["uet_web WSGI + SHA-256 Cache<br/>validate_query_request -> try_zero_cost_query"]
    W -->|"Meta / Off-Domain / Direct"| D["SemanticIntentRouter + uet_direct<br/>Verified lookups without LLM calls"]
    W -->|"Synthesis / Nuanced QA"| R["Track B Retrieval (BM25 + Year/Topic Scope)<br/>Reviewed UET evidence"]
    R --> G["Gemini 3.5 Flash Lite<br/>natural_grounded JSON + 5-Check Validator"]
    G -->|"Verified [E#] + Server Citations"| U
```

---

## Evaluation & Acceptance Gates Progression

Per `AGENTS.md`, the frozen `held-out40` baseline (`db720fb0`, pre-remediation) is preserved **unmodified** and never tuned on or re-run. All post-fix evaluations use **brand-new, lock-verified questions** (`0` collisions against `question_lock_registry` and `159` retained SQLite attempt journals).

### Historical UET acceptance

| Acceptance gate | Target | [`held-out40`](benchmarks/uet/results/final/report.md), `db720fb0` | [`post_t7_final`](benchmarks/uet/results/post_t7_final/report.md), `9b18296b` |
| :--- | :--- | :--- | :--- |
| End-to-end answer accuracy | ≥90% | 34/40 · NOT_MET | 24/24 · PASS |
| Strict evidence Recall@5, answerable | ≥90% | 33/35 | 20/20 |
| Citation semantic precision | ≥95%, zero hard errors | 40/40 | 25/25 |
| Complete cited-answer coverage, answerable | ≥90% | 31/35 · NOT_MET | 20/20 · PASS |
| False rejection, answerable | ≤10% | 1/35, plus two HTTP 502 responses | 0/20 |
| Critical misinformation | Zero observed | 0/40 | 0/24 |

### Later diagnostics

- Local `post_upgrade_40` passed **40/40** automated checks for response status, expected text, exclusions and the presence of citations for answerable cases. The runner did not independently measure ranked evidence recall or semantic citation precision. Its latency and model-call counts describe that local run only.
- The 9 December public exploratory runs scored **6 PASS / 28 PARTIAL / 16 FAIL** on 50 varied turns and **1 PASS / 4 FAIL / 15 BLOCKED** on 20 planned admissions turns. The runs preceded the closeout candidate and cover different questions. [Public evidence and local fixes](docs/UET_CLOSEOUT_AUDIT.md).
- The [multi-university VDT baseline](benchmarks/vdt/README.md) used a separate document-upload benchmark. It recorded **22/100** end-to-end accuracy on the development split. The planned independent 60-turn result remains unverified.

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
