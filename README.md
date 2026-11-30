# CampusAI — UET Admissions Assistant

CampusAI is an independent student project building a Vietnamese-language assistant for undergraduate admissions at the University of Engineering and Technology, Vietnam National University, Hanoi (VNU-UET). Its answers are designed to cite official sources. [UET admissions portal](https://tuyensinh.uet.vnu.edu.vn/)

[![CI](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml)

> Independent student project — not an official VNU-UET admissions portal (*Dự án sinh viên độc lập — không phải cổng tuyển sinh chính thức của UET*).

**Current status: `NOT_MET` (`T7 held-out40`: `4/6` Acceptance Gates PASS, `2/6` NOT_MET; public launch `T8` NOT OPENED; staging stays access-restricted).**

On the frozen `uet-lite-bm25` / `natural_grounded` candidate (`uet-pre-heldout` tag `db720fb0`, `40` questions / `41` provider calls / `0` transport errors): End-to-End Accuracy **`34/40` (`85.00%`, `NOT_MET`)**, Strict Recall@5 **`33/35` (`94.29%`, `PASS`)**, Citation Semantic Precision **`40/40` (`100.00%`, `0` hard errors, `PASS`)**, Complete Cited-Answer Coverage **`31/35` (`88.57%`, `NOT_MET`)**, False Rejection **`1/35` (`2.86%`, `PASS`)**, and Critical Misinformation **`0/40` (`PASS`)**. Local retrieval latency `p50=1ms / p95=2ms`; `$0` staging (`Vercel Hobby + Render Free + Upstash Redis Free`, `41.32 MB` container startup RSS, `16s` boot, `11/11` live security audit PASS) remains locked with `CAMPUSAI_STAGING_TOKEN`. [Held-out40 report](benchmarks/uet/results/final/report.md) · [Scores JSON](benchmarks/uet/results/final/scores.json) · [Measured quality & release report](docs/UET_FINAL_REPORT.md).

## Project status

The target corpus covers programmes, cutoffs, admissions methods, tuition and enrolment procedures for the 2020–2026 admissions cycles, plus verified provisional information for 2027. The offline retrieval pilot covers cutoffs for 2020–2026, 2026 programmes and quotas, selected 2026 admissions methods and procedures, 2026 entry thresholds, academic year 2026–2027 tuition and the provisional 2027 HSA outlook. Public deployment and acceptance remain incomplete. The screenshot below is from actual local inference; it does not represent a public deployment. [Data report](docs/UET_DATA.md) · [Roadmap](plan.md)

![Actual local CampusAI answer with official sources](docs/evidence/uet-baseline-20261129/uet-baseline20-20261129-r5/turn-6-source.png)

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
