"""Read-only UET admissions HTTP application."""

import json
import os
from threading import BoundedSemaphore
from urllib.parse import urlsplit
from uuid import uuid4

from .llm.client import LLMError, LLMRateLimitError, LLMResponseError
from .llm.failures import public_provider_failure
from .rag.uet_answer import answer_uet
from .rag.context import validate_history
from .http_transport import STATIC, WebError, _bytes_response, _json_response, _read


def make_uet_wsgi_app(bm25, dense, llm, *, max_concurrent_queries=2, manifest=None):
    items = bm25.items if dense is None else dense.items
    if not items or bm25.items != items:
        raise ValueError("UET indexes must contain the same nonempty corpus")
    manifest = manifest if dense is None else dense.manifest
    if not manifest:
        raise ValueError("UET corpus manifest is required")
    slots = BoundedSemaphore(max_concurrent_queries)
    generation_mode = os.environ.get("CAMPUSAI_UET_GENERATION_MODE", "legacy_claims")
    if generation_mode not in {"legacy_claims", "natural_grounded"}:
        raise ValueError("Invalid CAMPUSAI_UET_GENERATION_MODE")
    snapshot = manifest["corpus_id"]
    years = {row["metadata"]["admission_year"] for row in items}
    official_years = {row["metadata"]["admission_year"] for row in items
                      if row["metadata"]["status"] == "official"}
    assets = {
        "/": ("pages/admissions.html", "text/html"),
        "/uet-assets/admissions.css": ("styles/admissions.css", "text/css"),
        "/uet-assets/admissions.js": ("scripts/admissions.js", "text/javascript"),
    }

    def dispatch(environ, start_response):
        route = (environ.get("REQUEST_METHOD"), environ.get("PATH_INFO"))
        request_id = uuid4().hex

        def respond(body, status=200, retry_after=None):
            headers = [("Retry-After", str(retry_after))] if retry_after else []
            return _json_response({**body, "request_id": request_id}, start_response, status, extra=headers)

        if route[0] == "GET" and route[1] in assets:
            path, content_type = assets[route[1]]
            return _bytes_response((STATIC / path).read_bytes(), start_response, content_type + "; charset=utf-8")
        if route == ("GET", "/health"):
            return respond({"status": "ok"})
        if route == ("GET", "/ready"):
            return respond({"status": "ready", "snapshot": snapshot, "years": sorted(years, reverse=True),
                            "provisional_years": sorted(years - official_years),
                            "latest_official_year": max(official_years, default=None),
                            "index_built_at": manifest.get("created_at"),
                            "coverage": {str(year): sorted({row["metadata"].get("topic")
                                for row in items if row["metadata"]["admission_year"] == year
                                and row["metadata"].get("topic")}) for year in sorted(years)}})
        if route != ("POST", "/api/query"):
            return respond({"error": "not_found"}, 404)
        origin = environ.get("HTTP_ORIGIN")
        try:
            if (environ.get("HTTP_SEC_FETCH_SITE") == "cross-site"
                    or (origin and urlsplit(origin).netloc != environ.get("HTTP_HOST"))):
                return respond({"error": "cross_origin_denied"}, 403)
            if environ.get("CONTENT_TYPE", "").split(";", 1)[0].lower() != "application/json":
                return respond({"error": "unsupported_media_type"}, 415)
            payload = json.loads(_read(environ, 16 * 1024))
        except WebError as error:
            return respond({"error": "body_too_large" if error.status == 413 else "invalid_body"}, error.status)
        except (ValueError, RecursionError):
            return respond({"error": "invalid_request"}, 400)
        if not isinstance(payload, dict) or payload.keys() - {"question", "admission_year", "history"}:
            return respond({"error": "invalid_request"}, 400)
        question = payload.get("question")
        year = payload.get("admission_year")
        history = payload.get("history")
        try:
            validate_history(history)
        except ValueError:
            return respond({"error": "invalid_history"}, 400)
        if (not isinstance(question, str) or not question.strip() or len(question) > 1500
                or (year is not None and (type(year) is not int or not 2000 <= year <= 2099))):
            return respond({"error": "invalid_request"}, 400)
        if not slots.acquire(blocking=False):
            return respond({"error": "busy"}, 429, retry_after=1)
        try:
            answer = answer_uet(question.strip(), bm25, dense, llm, selected_year=year,
                                history=history, generation_mode=generation_mode)
            return respond({**answer, "snapshot": snapshot})
        except LLMRateLimitError as error:
            failure = public_provider_failure(error)
            return respond({"error": "provider_rate_limit", **failure}, 429,
                           retry_after=failure.get("retry_after_seconds", 60))
        except LLMResponseError:
            return respond({"error": "answer_validation_failed"}, 502)
        except LLMError as error:
            failure = public_provider_failure(error)
            return respond({"error": "provider_unavailable", **failure}, 503,
                           retry_after=failure.get("retry_after_seconds"))
        finally:
            slots.release()

    return dispatch
