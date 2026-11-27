"""Versioned, credential-free cache for grounded RAG answers."""

from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path
from uuid import uuid4
from contextlib import contextmanager
from collections.abc import Iterator
from typing import Any

from ..llm.cache import SQLiteLLMCache
from .claims import Claim
from .confidence import POLICY_VERSION
from .grounding import Citation, GroundedAnswer
from .schemas import SCHEMA_VERSION


PROMPT_VERSION = "grounding-context-v15"
GROUNDING_POLICY_VERSION = "grounding-v98"
ABSTENTION_POLICY_VERSION = "grounding-v3"


def source_policy_fingerprint(root: Path) -> str:
    """Bind persistent answers to the installed application, once at startup.

    Hash package source only, never user documents, configuration or secrets.
    Source-less installations retain caching within the process but cannot
    accidentally reuse another process's unidentifiable policy.
    """
    digest = hashlib.sha256()
    try:
        files = sorted(root.rglob('*.py'))
        if not files:
            raise OSError('No installed policy source')
        for path in files:
            name = path.relative_to(root).as_posix().encode('utf-8')
            content = path.read_bytes()
            digest.update(len(name).to_bytes(8, 'big'))
            digest.update(name)
            digest.update(hashlib.sha256(content).digest())
        return digest.hexdigest()
    except OSError:
        return 'process-' + uuid4().hex


# Do not walk the source tree on every question. Application upgrades require
# a process restart, which also loads a new policy and a new cache identity.
SOURCE_POLICY_FINGERPRINT = source_policy_fingerprint(Path(__file__).resolve().parents[1])


def normalize_question(question: str) -> str:
    """Normalize harmless formatting differences without changing meaning."""

    return re.sub(r"\s+", " ", question.strip()).casefold()


def build_rag_cache_key(
    *,
    question: str,
    language: str,
    doc_ids: list[str] | None,
    filters: dict[str, Any] | None,
    top_k: int,
    mode: str,
    corpus_version: str,
    model: str | None,
    context_budget: dict[str, int | float | None],
    prompt_version: str = PROMPT_VERSION,
    grounding_policy_version: str = GROUNDING_POLICY_VERSION,
    confidence_policy_version: str = POLICY_VERSION,
    calibration_artifact_sha256: str | None = None,
    abstention_policy_version: str = ABSTENTION_POLICY_VERSION,
    schema_version: str = SCHEMA_VERSION,
    request_context: dict | None = None,
) -> str:
    """Hash only canonical request semantics; never store secrets in the key."""

    payload = {
        "question": normalize_question(question),
        "language": language.casefold(),
        "doc_ids": sorted(doc_ids) if doc_ids is not None else None,
        "filters": filters or {},
        "top_k": int(top_k),
        "mode": mode,
        "corpus_version": corpus_version,
        "prompt_version": prompt_version,
        "grounding_policy_version": grounding_policy_version,
        "source_policy_fingerprint": SOURCE_POLICY_FINGERPRINT,
        "confidence_policy_version": confidence_policy_version,
        "calibration_artifact_sha256": calibration_artifact_sha256,
        "abstention_policy_version": abstention_policy_version,
        "schema_version": schema_version,
        "model": model or "none",
        "context_budget": context_budget,
        "request_context": request_context or {},
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class RAGAnswerCache:
    """SQLite-backed cache with process-local single-flight protection."""

    def __init__(self, path: str = ":memory:") -> None:
        self._store = SQLiteLLMCache(path)
        self._locks: dict[str, tuple[threading.Lock, int]] = {}
        self._guard = threading.RLock()

    def get(self, key: str) -> GroundedAnswer | None:
        cached = self._store.get(key)
        if cached is None:
            return None
        try:
            payload = json.loads(cached.text)
            citations = tuple(Citation(
                chunk_id=str(item["chunk_id"]),
                doc_id=str(item["doc_id"]),
                page=int(item["page"]),
                quote=str(item.get("quote", "")),
                section_path=str(item.get("section_path", "")),
                source_name=str(item.get("source_name", "")),
                page_range=tuple(item.get("page_range", [item["page"], item["page"]])),
                table_id=str(item.get("table_id", "")),
                source_hash=str(item.get("source_hash", "")),
                support_quote=str(item.get('support_quote','')),
            ) for item in payload.get("citations", []))
            return GroundedAnswer(
                answer=str(payload["answer"]),
                citations=citations,
                confidence=str(payload["confidence"]),
                abstained=bool(payload["abstained"]),
                reason=payload.get("reason"),
                cache_hit=True,
                claims=tuple(Claim(str(item.get("claim_id", "")), str(item.get("text", "")), str(item.get("type", "fact")), 1,
                                   tuple(item.get("citation_ids", [])), str(item.get("status", "supported")), float(item.get("support_score", 0.0)), ())
                              for item in payload.get("claims", []) if isinstance(item, dict)),
                evidence_status=str(payload.get("evidence_status", "found")),
                confidence_score=payload.get("confidence_score"),
                raw_confidence_score=payload.get("raw_confidence_score"),
                policy_version=str(payload.get("confidence_policy_version", POLICY_VERSION)),
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None

    def put(self, key: str, answer: GroundedAnswer) -> None:
        if not answer.abstained and answer.to_public_dict()["abstained"]:
            return
        cacheable_abstentions = {
            "no_retrieval_evidence",
            "no_relevant_evidence",
            "document_does_not_mention",
            "context_budget_exceeded",
            "model_abstained",
            "unsupported_claim",
            "contradicted_claim",
            "provider_abstained",
            "provider_abstention",
            "conflicting_evidence",
            "ambiguous_question",
        }
        if answer.abstained and answer.reason not in cacheable_abstentions:
            return
        if not answer.abstained and not answer.citations:
            return
        payload = json.dumps(answer.to_dict(), ensure_ascii=False, sort_keys=True)
        self._store.put(key, payload, {"kind": "basic_rag_grounded_answer"}, 0.0)

    @contextmanager
    def lock(self, key: str) -> Iterator[None]:
        # Count holders and waiters before acquisition. A lock cannot be
        # replaced while another request waits, and idle query keys do not
        # accumulate for the lifetime of the service.
        with self._guard:
            lock, users = self._locks.get(key, (threading.Lock(), 0))
            self._locks[key] = (lock, users + 1)
        try:
            with lock:
                yield
        finally:
            with self._guard:
                _, users = self._locks[key]
                if users == 1:
                    del self._locks[key]
                else:
                    self._locks[key] = (lock, users - 1)

    def clear(self) -> None:
        """Purge stored answer bodies after a corpus document is removed."""
        self._store.clear()

    def close(self) -> None:
        self._store.close()

    def __enter__(self) -> "RAGAnswerCache":
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()
