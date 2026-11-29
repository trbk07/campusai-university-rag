# CampusAI — UET Admissions Assistant

CampusAI is an independent student project building a Vietnamese-language assistant for undergraduate admissions at the University of Engineering and Technology, Vietnam National University, Hanoi (VNU-UET). Its answers are designed to cite official sources. [UET admissions portal](https://tuyensinh.uet.vnu.edu.vn/)

[![CI](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml)

Latest native development check stopped at 28/40 after five provider failures: 20 complete answers among 28 collected, one validation failure and two incomplete answers; twelve turns remain unattempted. This is partial development evidence, not final accuracy. [Measured report](benchmarks/uet/results/native-dev40-20261129/README.md).

## Project status

The target corpus covers programmes, cutoffs, admissions methods, tuition and enrolment procedures for the 2020–2026 admissions cycles, plus verified provisional information for 2027. The offline retrieval pilot covers cutoffs for 2020–2026, 2026 programmes and quotas, selected 2026 admissions methods and procedures, 2026 entry thresholds, academic year 2026–2027 tuition and the provisional 2027 HSA outlook. The public demo and acceptance evaluation are in progress. The screenshot below is from actual local inference; it does not represent a public deployment. [Data report](docs/UET_DATA.md) · [Roadmap](plan.md)

![Actual local CampusAI answer with official sources](docs/evidence/uet-baseline-20261129/uet-baseline20-20261129-r5/turn-6-source.png)

The preserved pilot contains 205 reviewed evidence records. The latest source candidate has 242 records, including UET's amended programme names/codes, scholarship opportunities, contact details and cross-page award conditions. Existing source-regression checks retrieve required development evidence; final answer accuracy and public HTTPS inference remain unverified. [Quality and release report](docs/UET_FINAL_REPORT.md) · [Completed-task tracker](plan.md#completed-work-tracker--updated-after-each-verified-task)

A small real-inference browser probe using the earlier pilot answered CN13 tuition, a CN15 follow-up and the online-IELTS restriction with official PDF citations, then abstained on missing 2028 tuition evidence. This is local functional evidence, not the final benchmark or validation of the amended-source candidate. The owner reviewed and authorized deletion of that older 1-minute-55-second video; compact evidence remains. [Saved responses and trace](docs/evidence/uet-native-20261129/results.json) · [Actual follow-up screenshot](docs/evidence/uet-native-20261129/turn-2-answer.png)

The unchanged-candidate 20-turn development baseline is complete: **11/20 semantically complete responses**, including six source-validation failures, two actual provider errors and one incomplete answer. The source-contract and error-label fixes passed 34 browser fixture checks and 3,457 offline tests; all six CI jobs for `69bd4656` passed. The fresh development check is stopped at 28/40 after repeated provider failures. Durable public admission and ingress components pass 33 offline boundary checks; the current tree passes 3,490 offline tests and all six CI jobs for `8e599156`. Held-out accuracy and public HTTPS inference remain unverified. [Baseline report](benchmarks/uet/results/native-baseline-20261129/README.md)

## Data and retrieval

- Reviewed evidence records carry source URLs, SHA-256 digests, admissions years and document locations. Sources include public HTML pages, PDFs and image tables.
- BM25 and BGE-M3 search eligible records for the requested year. Reciprocal rank fusion combines their rankings.
- The provisional 2027 outlook appears only for explicit 2027 HSA queries. [Build instructions and coverage](docs/UET_DATA.md)

## Development

Install Python 3.11–3.14 and uv, then run the offline checks.

```powershell
uv sync --locked --extra dev --extra crawl
uv run --no-sync python -m pytest -q tests
uv run --no-sync python -m scripts.dev.secret_scan
```

See the migration notes for the reusable components and the status of the existing runtime. The VDT baseline provides historical evaluation evidence. [Migration notes](docs/UET_MIGRATION.md) · [VDT baseline](docs/VDT_BASELINE_20261127.md)
