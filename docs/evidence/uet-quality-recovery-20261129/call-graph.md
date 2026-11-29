# Active UET request call graph

Source inspection on 29 November 2026; no inference, browser request, or legacy service change. This satisfies the T3.1 audit, not the G2 implementation gate.

Public construction: `scripts/operations/serve_uet_public.py:main` -> `scripts/operations/uet_public.py:build_public_application` -> `scripts/operations/serve_uet.py:build_application` -> `campusai.uet_web.make_uet_wsgi_app`. Durable admission and trusted ingress wrap that application. Local construction starts directly at `serve_uet.py`.

Active `POST /api/query`: `campusai.uet_web.dispatch` -> `campusai.rag.uet_answer.answer_uet` -> `campusai.rag.uet_evidence.collect_uet_evidence` -> `resolve_uet_question` -> `campusai.retrieval.uet.retrieve_uet`. Context syntax is checked by `campusai.rag.context.validate_history`; UET-specific scope resolution lives in `uet_evidence.py`. The core validates again after retrieval, builds the provider payload and constructs source cards from packed records; `natural_grounded` invokes `uet_grounded.py`.

`web.py` supplies HTTP/static helpers. The legacy `api.py` and `rag/service.py` are not the active UET answer service. Do not patch those legacy services to implement G2.

Remaining G2 gaps found during this audit: consecutive dash/slash year pairs are currently collapsed without checking that they denote an academic year; the recursive user-anchor resolver does not enforce a two-user-turn limit. The required dedicated 18-test context gate has not been supplied. Leave T3.2-T3.4 unchecked.
