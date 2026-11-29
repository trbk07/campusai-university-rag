# CampusAI UET migration

Commit `4eba88241c7fe4d2742d1c84d472ec0a3c59786c` identifies the legacy runtime for rollback. Source snapshots live under `data/uet/` alongside separate UET indexes. The release remote is `origin`, pointing to `trbk07/campusai-university-rag`.

| Component | Migration decision |
| --- | --- |
| `scripts/operations/serve.py`, `src/campusai/web.py`, `api.py` | Reuse WSGI startup, health and query handling. Disable upload, deletion, feedback and metrics routes in the public backend before release. |
| `ingestion/pipeline.py`, `chunker.py`, `table_extractor.py` | Reuse native PDF extraction and page provenance. The UET HTML reader preserves headings, rows, columns and merged cells. |
| `retrieval/bm25_index.py`, `dense_index.py`, `fusion.py` | Reuse BM25, BGE-M3 and reciprocal rank fusion. The pinned encoder revision is in `configs/local/dense-manifest.json`. |
| `rag/`, `llm/`, `ui/` | Reuse provider orchestration, grounding, schemas and chat components. Audit callers before removing academic routing and PDF management from the UET runtime. |
| `evaluation/`, `benchmarks/`, retained journals | Preserve historical evidence for reproducibility and question locks. Evaluate UET using its own question bank. |

The initial working-tree baseline passed 3,382 tests with `.venv/Scripts/python.exe -m pytest -q tests -p no:cacheprovider --basetemp .tmp/pytest-uet-d1`. The secret scan passed. Those results describe the existing runtime. Source collection sent no inference requests.

## Current runtime boundary and support

The explicit UET entrypoint is `scripts.operations.serve_uet`. It loads the reviewed BM25/dense indexes, pins the existing primary provider, serves `admissions.html/css/js` through `make_uet_wsgi_app`, and invokes only the short UET scope/retrieval/answer service. Upload, document deletion, feedback writes, jobs, internal metrics and arbitrary file serving have no routes in this app. The legacy launcher remains explicit and is not a public UET route. Shared response helpers still import the legacy web module and its dependencies; this coupling is retained, not presented as complete legacy source removal.

| Requested subject | Reviewed active coverage | Limit |
| --- | --- | --- |
| Cutoffs | 2020:11, 2021:15, 2022:19, 2023:17, 2024:19, 2025:20, 2026:20 records | Method/scale is source-specific; no admission prediction |
| Programmes/quotas | 23 records for 2026 | Amended names/codes and pilot footnotes retained |
| Methods and entry thresholds | 23 and 21 records for 2026 | Shared conditions and score conversions remain material |
| Tuition and scholarships | 21 and 20 records for 2026 | Annual 2026-2027 tuition; conditional scholarships, no guarantee |
| Applications/enrolment/contact | 5/5/1 records for 2026 | Conflicting application dates remain quarantined |
| HSA outlook | 2 provisional 2027 records | Exam outlook only, not confirmed UET admissions policy |
| Historical methods/tuition/procedures | Not indexed for 2020-2025 | Abstain; do not infer from 2026 |

These counts describe source records, not proven answer coverage. Keep the source manifest, bank and gates separate. Default year uses the latest reviewed official season for the requested topic; explicit year takes priority. No live crawling or OCR runs in the query path.

## Query scope

`collect_uet_evidence` resolves the admissions year and topic before invoking BM25 and BGE-M3. A year in the question takes precedence over the UI selection. Tuition requests for an academic year such as 2026–2027 use its starting admissions year. Multiple independent years clarify. Unknown or multiple topic hints still reach authorized retrieval. The HSA outlook requires an explicit exam topic and 2027 scope. Bounded user-only history supplies short follow-up context.

Offline checks against the 170-record pilot exercised tuition for academic year 2026–2027, 2020 cutoffs, the provisional 2027 HSA outlook, a missing 2027 tuition source and an ambiguous multi-year cutoff request.

`answer_uet` uses the existing structured LLM client to generate concise Vietnamese claims with exact support quotes. The server validates local IDs, literal quote fidelity and numeric/code markers, then derives citations from index metadata. These checks do not establish semantic entailment or complete conditions; acceptance evaluation remains required. Explicit programme codes and a topic constrain matching-topic candidates while preserving shared code-free conditions; topic hints alone do not hide cross-section official evidence before ranking and require evidence for every requested code. [Current quality and limitations](UET_FINAL_REPORT.md)

## Read-only HTTP backend

With the pinned encoder, a built UET index and the existing free-tier provider credential configured, start the local backend with:

```powershell
uv run --no-sync python -m scripts.operations.serve_uet data/uet/index-pilot-methods
```

Open the loopback URL printed by the command to use the Vietnamese admissions interface. The frontend loads available years from `GET /ready` and submits `question` and optional `admission_year` to `POST /api/query`. Source links use the official host and physical PDF page when available. The adapter also serves `GET /health`, bounds request size and concurrent queries, and maps provider failures to public error codes. Requests to legacy document and metrics routes return 404.

Offline WSGI tests exercised HTML and asset delivery, year metadata, the citation response, request validation and the route allowlist with a test provider. JavaScript syntax was checked with Node.js. Live provider relevance and deployment controls still need verification.

The 29 November controlled browser check passed 28 UI/transport checks with the actual UET assets and WSGI adapter, including responsive widths, drawer focus, copy/reset, XSS escaping, source metadata, error states and abort. This fixture run made no inference requests. The backend now reports topic coverage and index build time and returns citation title/year metadata. [Evidence and limitations](UET_FINAL_REPORT.md#browser-and-ci-evidence)

## Private container

The UET Compose file reuses the existing image and starts the read-only application through the container entrypoint. It mounts the verified index and model cache read-only, places provider quota state in a named volume, and publishes port 8000 on host loopback.

```powershell
docker compose -f compose.uet.yaml up --build
```

Set `GEMINI_API_KEY` in the environment. If your snapshots are elsewhere, set `CAMPUSAI_UET_INDEX_DIR` and `CAMPUSAI_UET_MODEL_DIR` before running Compose. The model directory must contain the pinned `bge-m3/<revision>` snapshot.

The Compose file was parsed locally and the application builder returned successful readiness using the real pilot and verified encoder files. Docker is unavailable on the development machine. CI for `fbc4ab02` passed the CPU image build, imports and read-only fixture smoke; a real-index hosted container is still unverified. The loopback profile requires separate public hosting and HTTPS controls. The amended source candidate is separate from the pilot; see [source migration and reproduction](UET_DATA.md#amended-source-candidate--29-november).
