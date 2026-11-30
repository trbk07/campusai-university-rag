"""Read-only UET admissions HTTP application."""

from collections import OrderedDict
from hashlib import sha256
import json
import os
from threading import BoundedSemaphore, Lock
from urllib.parse import urlsplit
from uuid import uuid4

from .llm.client import LLMError, LLMRateLimitError, LLMResponseError
from .llm.failures import public_provider_failure
from .rag.uet_answer import answer_uet
from .rag.context import validate_history
from .request_timings import capture_request
from .http_transport import STATIC, WebError, _bytes_response, _json_response, _read

_DEFAULT_ANSWER_UET = answer_uet


class _NeedsLLMError(Exception):
    """Sentinel raised when a request cannot be satisfied without invoking the LLM."""


class _NoLLMProbe:
    def generate_json(self, prompt, *, schema):
        raise _NeedsLLMError()


class _VersionedAnswerCache:
    """In-memory bounded SHA-256 cache bound to corpus version; stores no questions on disk."""

    def __init__(self, version_key: str, *, maxsize: int = 256) -> None:
        self.version_key = version_key
        self.maxsize = maxsize
        self._lock = Lock()
        self._entries: OrderedDict[str, dict] = OrderedDict()

    def make_key(self, question: str, selected_year: int | None, history: list | None,
                 generation_mode: str, *, resolved_scope: tuple | None = None) -> str:
        user_tail = [turn["content"] for turn in (history or []) if turn.get("role") == "user"][-2:]
        payload = {
            "v": self.version_key,
            "mode": generation_mode,
            "year": selected_year,
            "q": " ".join(question.split()).casefold(),
            "h": [" ".join(item.split()).casefold() for item in user_tail],
            "resolved": resolved_scope,
        }
        return sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()

    def get(self, key: str) -> dict | None:
        with self._lock:
            hit = self._entries.get(key)
            if hit is not None:
                self._entries.move_to_end(key)
            return dict(hit) if hit is not None else None

    def put(self, key: str, value: dict) -> None:
        if value.get("status") != "answered" or value.get("degraded_fallback"):
            return
        with self._lock:
            self._entries[key] = dict(value)
            self._entries.move_to_end(key)
            if len(self._entries) > self.maxsize:
                self._entries.popitem(last=False)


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
    version_key = "|".join(str(part or "") for part in (
        snapshot, manifest.get("corpus_hash"), manifest.get("created_at"), len(items)
    ))
    answer_cache = _VersionedAnswerCache(version_key)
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
            unpatched = answer_uet is _DEFAULT_ANSWER_UET
            cache_key = None
            if unpatched:
                cache_key = answer_cache.make_key(question.strip(), year, history, generation_mode)
                cached = answer_cache.get(cache_key)
                if cached is not None:
                    return respond({**cached, "snapshot": snapshot, "cache_hit": True})
            with capture_request():
                answer = answer_uet(
                    question.strip(),
                    bm25,
                    dense,
                    llm,
                    selected_year=year,
                    history=history,
                    generation_mode=generation_mode,
                    **({"allow_provider_fallback": True} if unpatched else {}),
                )
            if unpatched and cache_key is not None:
                answer_cache.put(cache_key, answer)
            return respond({**answer, "snapshot": snapshot})
        except LLMRateLimitError as error:
            failure = public_provider_failure(error)
            return respond({"error": "provider_rate_limit", **failure}, 429,
                           retry_after=failure.get("retry_after_seconds", 60))
        except LLMResponseError as error:
            suggested = getattr(error, "suggested_sources", None)
            extra = {"suggested_sources": suggested} if isinstance(suggested, list) and suggested else {}
            return respond({"error": "answer_validation_failed", **extra}, 502)
        except LLMError as error:
            failure = public_provider_failure(error)
            return respond({"error": "provider_unavailable", **failure}, 503,
                           retry_after=failure.get("retry_after_seconds"))
        finally:
            slots.release()

    def try_zero_cost_query(environ, start_response, *, body_bytes: bytes):
        """Serve valid requests that need 0 LLM calls (cache/meta/direct) without consuming AI quota."""
        if answer_uet is not _DEFAULT_ANSWER_UET:
            return None
        origin = environ.get("HTTP_ORIGIN")
        if (environ.get("HTTP_SEC_FETCH_SITE") == "cross-site"
                or (origin and urlsplit(origin).netloc != environ.get("HTTP_HOST"))):
            return None
        if environ.get("CONTENT_TYPE", "").split(";", 1)[0].lower() != "application/json":
            return None
        try:
            payload = json.loads(body_bytes)
        except (ValueError, UnicodeDecodeError, RecursionError):
            return None
        if not isinstance(payload, dict) or payload.keys() - {"question", "admission_year", "history"}:
            return None
        question = payload.get("question")
        year = payload.get("admission_year")
        history = payload.get("history")
        try:
            validate_history(history)
        except ValueError:
            return None
        if (not isinstance(question, str) or not question.strip() or len(question) > 1500
                or (year is not None and (type(year) is not int or not 2000 <= year <= 2099))):
            return None
        if not slots.acquire(blocking=False):
            return None
        request_id = uuid4().hex
        try:
            cache_key = answer_cache.make_key(question.strip(), year, history, generation_mode)
            cached = answer_cache.get(cache_key)
            if cached is not None:
                return _json_response({**cached, "snapshot": snapshot, "cache_hit": True, "request_id": request_id}, start_response, 200)
            with capture_request():
                answer = answer_uet(
                    question.strip(),
                    bm25,
                    dense,
                    _NoLLMProbe(),
                    selected_year=year,
                    history=history,
                    generation_mode=generation_mode,
                    allow_provider_fallback=False,
                )
            answer_cache.put(cache_key, answer)
            return _json_response({**answer, "snapshot": snapshot, "request_id": request_id}, start_response, 200)
        except _NeedsLLMError:
            return None
        finally:
            slots.release()

    dispatch.try_zero_cost_query = try_zero_cost_query
    return dispatch
