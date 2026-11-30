# CampusAI — UET Admissions Assistant

CampusAI is an independent student project building a Vietnamese-language assistant for undergraduate admissions at the University of Engineering and Technology, Vietnam National University, Hanoi (VNU-UET). Its answers are designed to cite official sources. [UET admissions portal](https://tuyensinh.uet.vnu.edu.vn/)

[![CI](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml)

> Independent student project — not an official VNU-UET admissions portal (*Dự án sinh viên độc lập — không phải cổng tuyển sinh chính thức của UET*).

**Live `$0` Public Web App:** **`https://uet-admissions.vercel.app`** (Frontend on Vercel Hobby · Read-only API on Render Free [`https://campusai-uet-admissions-api.onrender.com/ready`](https://campusai-uet-admissions-api.onrender.com/ready) · Persistent quota state on Upstash Redis Free · Retrieval profile **`uet-lite-bm25`** + `natural_grounded` + `gemini-3.5-flash-lite`).

## Public Launch & Benchmark Results

### Live Infrastructure, RAM & Cold-Start Measurements (`$0` Free Tier, No Credit Card)

- **Deployed Profile (`T8.1`, `dep-dc6ojq56e07s73ek6nqg` at `a0da516`, serving parity with `9b18296b` / tag `uet-post-t7-final`):** `uet-lite-bm25` (BM25 over 242 reviewed UET records across `2020–2026` plus verified provisional `2027` HSA outlook).
- **Host Footprint & Latency:** Lite container CI startup peak **`41.32 MB` RSS / `29.88 MB` cgroup** (`46355348459`); Render Free deploy duration **`36.3s`** (`512 MB` RAM / `0.15 CPU` limit, sleeps after 15 min idle, ~`16s` cold boot / ~`8s` restart measured at staging); live `/ready` **`361 ms`** (desktop) / **`400 ms`** (mobile); answered local `post_t7_final` `p50=1.1385s` / `p95=1.562s` (`max=1.827s`, retrieval `p95=2 ms`); public external smoke `0.503s–6.291s`.
- **Durable State & Security (`H2` + `T8.1`):** Upstash Redis Free stores only `daily_quota_counter` and `circuit_breaker_state` (`0` PII, persisted live across restarts to `admission:daily_count = 18` and `daily_attempts = 9`). Unauthenticated public security audit (`scripts/release/audit_uet_staging_security.py`): **`9/9` PASS** (`200` `/ready`, `404` non-public routes, `403` foreign CORS, strict `413` `>16 KiB`, strict `400` `>1500` chars & extra schema key, `429 client_rate` + `Retry-After` immune to forged `X-Forwarded-For`).

### External Public Smoke (`https://uet-admissions.vercel.app/`, 6 Fresh Turns)

Six genuinely unasked questions ran cleanly across Desktop (`1440x900`) and Mobile (`390x844`) with zero rate-limit errors, zero browser exceptions, zero horizontal overflow, and verified `200 OK` official HTML/PDF citations ([smoke summary](docs/evidence/uet-public-smoke-20261130/smoke-summary.json)): `Turn 1` (`CN20` programme/code/quota, `6.287s`), `Turn 4` (`CN9` tuition, `2.009s`), `Turn 5` (`CN9` follow-up quota, `1.759s`), and `Turn 6` (`2028` unannounced year refusal, `0.503s`) all behaved as expected; `Turn 2` (`1.513s`) safely declined a mismatched code+name pair (`CN11` paired with `Thiết kế công nghiệp và đồ họa` instead of `CN18`) with zero hallucination; `Turn 3` (`SAT` 2026 minimum threshold, `6.291s`) hit a fail-closed `HTTP 502` validation block (documented edge limitation; zero fabricated answer shown).

![Live public Desktop UI with grounded CN20 answer and official UET citations](docs/evidence/uet-public-smoke-20261130/desktop-answered.png)

![Live public Mobile UI (390x844) with grounded CN9 follow-up answer and citation](docs/evidence/uet-public-smoke-20261130/mobile-answered.png)

### Six Acceptance Gates (`held-out40` Baseline vs Owner-Authorized `post_t7_final`)

Per `AGENTS.md` and Master Plan v3.3, the initial frozen `held-out40` (`40/40` locked forever, never tuned on or re-run) scored **`NOT_MET` (`4/6`)** on `uet-pre-heldout` (`db720fb0`, `40` questions / `41` provider calls). After owner-authorized bounded remediation (`9b18296b`, Round 1 40-turn diagnostic [summary](benchmarks/uet/results/post_t7_independent/summary.json) `41` calls), a fresh 24-turn independent blind cohort **`post_t7_final`** (`17f1361d`, `24` questions / `23` provider calls / `0` transport errors) passed **`6/6` Acceptance Gates (`100%`)**:

| Acceptance Gate | Threshold | Frozen `held-out40` (`db720fb0`, `40` q / `41` calls) | Final `post_t7_final` (`17f1361d`, `24` q / `23` calls) |
| :--- | :--- | :--- | :--- |
| 1. End-to-End Answer Accuracy | `>= 90%` | `34 / 40` (`85.00%` — `NOT_MET`) | **`24 / 24` (`100.00%` — `PASS`)** |
| 2. Strict Evidence Recall@5 (answerable) | `>= 90%` | `33 / 35` (`94.29%` — `PASS`) | **`20 / 20` (`100.00%` — `PASS`)** |
| 3. Citation Semantic Precision | `>= 95% & 0 err` | `40 / 40, 0 err` (`100.00%` — `PASS`) | **`25 / 25, 0 err` (`100.00%` — `PASS`)** |
| 4. Complete Cited-Answer Coverage (answerable) | `>= 90%` | `31 / 35` (`88.57%` — `NOT_MET`) | **`20 / 20` (`100.00%` — `PASS`)** |
| 5. False Rejection Rate (answerable) | `<= 10%` | `1 / 35` (`2.86%`, +2 `502` — `PASS`) | **`0 / 20` (`0.00%` — `PASS`)** |
| 6. Critical Misinformation | `== 0` | `0 / 40` (`PASS`) | **`0 / 24` (`PASS`)** |

Reports: [Final post-T7 report](benchmarks/uet/results/post_t7_final/report.md) · [Final scores JSON](benchmarks/uet/results/post_t7_final/scores.json) · [Locked held-out40 report](benchmarks/uet/results/final/report.md) · [Locked held-out40 JSON](benchmarks/uet/results/final/scores.json) · [Measured quality & release report](docs/UET_FINAL_REPORT.md).

## Project status & Historical Audit Trail

The target corpus covers programmes, cutoffs, admissions methods, tuition and enrolment procedures for the 2020–2026 admissions cycles, plus verified provisional information for 2027. Public production uses the reviewed 242-record index (`uet-release-reviewed-source-candidate-20261129`). [Data report](docs/UET_DATA.md) · [Roadmap](plan.md) · [Public runtime architecture](docs/UET_PUBLIC_RUNTIME.md).

![Historical local CampusAI answer screenshot](docs/evidence/uet-baseline-20261129/uet-baseline20-20261129-r5/turn-6-source.png)

The preserved pilot contains 205 reviewed evidence records. The latest source candidate has 242 records, including UET's amended programme names/codes, scholarship opportunities, contact details and cross-page award conditions. Existing source-regression checks retrieve required development evidence; final answer accuracy and public HTTPS inference remain unverified. [Quality and release report](docs/UET_FINAL_REPORT.md) · [Completed-task tracker](plan.md#completed-work-tracker--updated-after-each-verified-task)

A small real-inference browser probe using the earlier pilot answered CN13 tuition, a CN15 follow-up and the online-IELTS restriction with official PDF citations, then abstained on missing 2028 tuition evidence. This is local functional evidence, not the final benchmark or validation of the amended-source candidate. The owner reviewed and authorized deletion of that older 1-minute-55-second video; compact evidence remains. [Saved responses and trace](docs/evidence/uet-native-20261129/results.json) · [Actual follow-up screenshot](docs/evidence/uet-native-20261129/turn-2-answer.png)

The unchanged-candidate 20-turn development baseline completed with **11/20 semantically complete responses**. The distinct post-remediation check stopped at 28/40 after five provider failures: 20 complete collected answers, one validation failure and two incomplete answers; 12 remain NOT_RUN. The earlier production transport/static-build phase passed 50 focused tests/1 local skip, 3,519 full offline tests/1 skip and 34 Chrome fixture checks. All six production-source CI jobs for `ff2b7546` PASS, including static packaging and CPU container/Compose fixtures. A separate 17-check Chrome run verifies the static build against distinct loopback HTTPS origins/Waitress/CORS using fixtures; public TLS and inference remain unverified. No held-out accuracy gate or public HTTPS inference deployment is claimed. [Quality report](docs/UET_FINAL_REPORT.md) | [Public runtime](docs/UET_PUBLIC_RUNTIME.md) | [Baseline report](benchmarks/uet/results/native-baseline-20261129/README.md)

The four saved development retrieval variants now share a fully reviewed common pool of1,390 query/record judgments. Selected serving strict Recall@5 is66/70, packing68/70 and MRR@10 is0.9548; four programme top-five regressions remain. These whole source-witness development scores do not measure final answer accuracy. That phase's full offline rerun passed 3,532 tests/1 skip; the report retains an earlier intermittent Windows socket-reset failure with unresolved root cause. [Common-pool review](benchmarks/uet/results/union-adjudication-20261129/README.md).

The earlier bounded change (post-dev generic fix 1/2) preserves safe provider-overload/timeout reasons and actual Retry-After hints in the Vietnamese UI, with no automatic resend. All five historical dev provider failures retain normalized overload tags; raw upstream wire data and current availability remain unverified. Validation passes 49 focused tests, 47 actual-Chrome fixture checks and 3,544 full offline tests/1 Windows symlink skip. All six CI jobs for source `82341854` PASS (Linux/Windows matrix, package and container/public Compose fixtures). [CI receipt](docs/evidence/uet-provider-feedback-20261129/ci.json). This changes feedback only; inference recovery, two answer-completeness gaps and public deployment remain open. [Scoped evidence](docs/evidence/uet-provider-feedback-20261129/README.md).

The final permitted generic trial (2/2), source `d892b664`, makes qualifications a required section of the same generation response and retains one provider call and the critical source/year/number/fragment guards. All six exact-source CI jobs PASS, alongside 43 focused and 3,558 full root offline passes/1 skip (including five unrelated owner tests excluded from staging). Both preselected native segments completed: seven HTTP 200 / seven successful provider attempts, three cited answers and four insufficient-evidence responses. Same-agent original-source review finds **2/7 complete responses**, **2/4 complete cited answers among answerable turns**, one false rejection and **4/4 supported emitted citation cards**. Generated qualifications appear in all three answered turns, but completeness remains NOT MET; this does not prove improvement over historical candidates or repair their locked omissions. Buffer 0, generic trials 2/2 and retrieval variants 4/4 consumed. Held-out40 stays unopened and public inference is not released. [Results, per-fact review, CI and videos](docs/evidence/uet-qualification-contract-20261129/README.md).

A later read-only preflight confirms authenticated model-metadata reachability, while saved-draft replay retains the known semantic failures. This historical observation did not establish inference recovery. The owner subsequently reported Free Tier eligibility with 15 RPM, 250,000 input TPM and 500 RPD, with Billing not set up; this is not an independently authenticated dashboard observation. [Release-prerequisite audit](docs/evidence/uet-release-blockers-20261129/README.md).

One subsequently preselected, genuinely unasked browser turn returned a supported answer about the absence of 2026 preliminary selection, with the correct amended official PDF/physical-page citation. Exactly one Gemini attempt succeeded; total latency was 69.407 seconds, including 60.165 seconds in the first-query dense stage. This single functional observation does not establish provider stability, fix the known completeness gaps, resume stopped dev40 or form a final accuracy score. [Response, source review, trace, screenshots and recording metadata](docs/evidence/uet-provider-recovery-20261129/README.md). The owner reviewed the 98.3-second MP4 and authorized its deletion; compact evidence remains.

The exact frozen index and pinned BGE-M3 now pass an isolated Linux CPU-container startup measurement: **11.926 seconds**, **2.20 GB sampled peak/ready process RSS**, no OOM under 2 CPU/6 GiB. Actual isolation and disabled healthcheck are verified; all six source CI jobs PASS. This fresh-process measurement has warm host page cache and no provider/server, so it does not prove minimum host RAM, inference recovery or public deployment. [Measured evidence and limits](docs/evidence/uet-linux-startup-20261129/accepted/README.md).

## Data and retrieval

- Reviewed evidence records carry source URLs, SHA-256 digests, admissions years and document locations. Sources include public HTML pages, PDFs and image tables.
- BM25 and BGE-M3 search eligible records for the requested year. Reciprocal rank fusion combines their rankings.
- The provisional 2027 outlook appears only for explicit 2027 HSA queries. [Build instructions and coverage](docs/UET_DATA.md)

## Development

Install Python and uv, then run the core offline checks below. Use Python 3.12 for the full model/OCR setup in the linked UET guide; the locked OCR dependency is incompatible with Python 3.14. A separate immutable-source export/fresh Python 3.12.13 environment passed installation, compatibility/import checks and 3,533 tests with 7 prerequisite skips. [Measured scope and retained failed attempts](docs/evidence/uet-clean-install-20261129/README.md).

```powershell
uv sync --locked --extra dev --extra crawl --extra server
uv run --no-sync python -m pytest -q tests
uv run --no-sync python -m scripts.dev.secret_scan
```

For the admissions application, follow the [UET local installation and launch guide](docs/operations/local-install.md); it uses the reviewed index and the read-only UET entrypoint. See the migration notes for the reusable components and the status of the existing runtime. The VDT baseline provides historical evaluation evidence. [Migration notes](docs/UET_MIGRATION.md) · [VDT baseline](docs/VDT_BASELINE_20261127.md)
