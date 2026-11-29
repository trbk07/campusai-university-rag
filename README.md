# CampusAI — UET Admissions Assistant

CampusAI is an independent student project building a Vietnamese-language assistant for undergraduate admissions at the University of Engineering and Technology, Vietnam National University, Hanoi (VNU-UET). Its answers are designed to cite official sources. [UET admissions portal](https://tuyensinh.uet.vnu.edu.vn/)

[![CI](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml)

## Project status

The target corpus covers programmes, cutoffs, admissions methods, tuition and enrolment procedures for the 2020–2026 admissions cycles, plus verified provisional information for 2027. The offline retrieval pilot covers cutoffs for 2020–2026, 2026 programmes and quotas, selected 2026 admissions methods and procedures, 2026 entry thresholds, academic year 2026–2027 tuition and the provisional 2027 HSA outlook. The public demo and acceptance evaluation are in progress. The image shows the design reference. [Data report](docs/UET_DATA.md) · [Roadmap](plan.md)

![Desktop design for CampusAI UET](docs/design/desktop-welcome.png)

The preserved pilot contains 205 reviewed evidence records. A separate 237-record source candidate now includes UET's amended programme names/codes, scholarship opportunities and contact details. Its offline source regression retrieved all required evidence for 19/19 answerable development turns and correct absence for 1/1. These are retrieval checks; final answer accuracy and public HTTPS inference remain unverified. [Quality and release report](docs/UET_FINAL_REPORT.md) · [Completed-task tracker](plan.md#completed-work-tracker--updated-after-each-verified-task)

A small real-inference browser probe using the earlier pilot answered CN13 tuition, a CN15 follow-up and the online-IELTS restriction with official PDF citations, then abstained on missing 2028 tuition evidence. This is local functional evidence, not the final benchmark or validation of the amended-source candidate. The native recording lasts 1 minute 55 seconds and stays local under the video-retention policy. [Saved responses and trace](docs/evidence/uet-native-20261129/results.json) · [Actual follow-up screenshot](docs/evidence/uet-native-20261129/turn-2-answer.png)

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
