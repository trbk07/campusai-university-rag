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
