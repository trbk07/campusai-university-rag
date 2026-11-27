"""Search one or many per-document indexes and preserve chunk provenance."""

from __future__ import annotations

import json
import hashlib
import math
import re
import time
from dataclasses import dataclass, replace
from collections import OrderedDict
from pathlib import Path
from threading import RLock, local

from .bm25_index import BM25Index, BM25Statistics
from .dense_index import DenseIndex
from .fusion import reciprocal_rank_fusion
from .reranker import Reranker
from .calibration import CalibrationError, RetrievalPolicy
from .confidence import LEGACY_CONFIDENCE_MODEL
from .contracts import RETRIEVAL_MODES, RETRIEVAL_SCHEMA_VERSION, validate_filters
from .dense_index import IndexNotFoundError
from .routing import RoutingTrace, choose_route, detected_codes, detected_course_codes
from .negative import negative_query_reason
from .rerank_policy import Phase7Policy
from .cross_encoder_provider import RerankCandidate, RerankerProvider, RerankerUnavailable
from .tokenizer_vi import normalize_retrieval_query, normalized_tokens, retrieval_text, corpus_typo_expansion, source_body


@dataclass(frozen=True)
class RetrievalResult:
    chunk_id: str
    doc_id: str
    page: int
    content: str
    content_type: str
    score: float
    retriever: str
    metadata: dict
    rank: int = 1
    raw_score: float | None = None
    fusion_score: float | None = None
    confidence_score: float | None = None
    confidence_features: dict[str, float] | None = None
    retriever_ranks: dict[str, int] | None = None
    retriever_sources: tuple[str, ...] = ()
    deduplicated: bool = False
    reranker_score: float | None = None
    schema_version: str = RETRIEVAL_SCHEMA_VERSION

    @property
    def page_range(self) -> tuple[int, int]:
        value = self.metadata.get("page_range", [self.page, self.page])
        return int(value[0]), int(value[1])

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id, "doc_id": self.doc_id, "page": self.page,
            "page_range": list(self.page_range), "content": self.content,
            "content_type": self.content_type, "score": self.score,
            "raw_score": self.raw_score, "fusion_score": self.fusion_score,
            "confidence_score": self.confidence_score,
            "confidence_features": dict(self.confidence_features or {}),
            "retrieval_mode": self.retriever, "rank": self.rank,
            "retriever_ranks": dict(self.retriever_ranks or {}),
            "retriever_sources": list(self.retriever_sources),
            "deduplicated": self.deduplicated, "metadata": dict(self.metadata),
            "schema_version": self.schema_version,
        }


class HybridRetriever:
    def __init__(
        self,
        index_root: str | Path = "data/index",
        rrf_k: int = 3,
        reranker: Reranker | None = None,
        query_cache_size: int = 128,
        rerank_candidate_limit: int = 8,
        candidate_limit: int = 40,
        rrf_weights: tuple[float, float] = (1.0, 1.2),
        policies: dict[str, RetrievalPolicy] | None = None,
        phase7_provider: RerankerProvider | None = None,
        phase7_policy: Phase7Policy | None = None,
        phase7_enabled: bool = False,
        dense_device: str | None = None,
        dense_model_name: str | None = None,
        dense_model_revision: str | None = None,
    ) -> None:
        if dense_device not in {None, "cpu", "cuda", "cuda:0"}:
            raise ValueError("unsupported dense serving device")
        self._dense_device = dense_device
        if (dense_model_name is None) != (dense_model_revision is None):
            raise ValueError('dense model name and revision must be pinned together')
        self._expected_dense_model = dense_model_name
        self._expected_dense_revision = dense_model_revision
        self.index_root = Path(index_root)
        self.rrf_k = rrf_k
        self.reranker = reranker
        self.query_cache_size = max(0, query_cache_size)
        self.rerank_candidate_limit = max(1, rerank_candidate_limit)
        self.candidate_limit = max(1, candidate_limit)
        if len(rrf_weights) != 2 or any(weight < 0 for weight in rrf_weights):
            raise ValueError("rrf_weights must contain non-negative BM25 and dense weights")
        self.rrf_weights = tuple(float(weight) for weight in rrf_weights)
        self.policies = dict(policies or {})
        self.phase7_provider = phase7_provider
        self.phase7_policy = phase7_policy
        self.phase7_enabled = phase7_enabled
        self.phase7_activation_reason = "active" if phase7_enabled else "feature_disabled"
        if phase7_enabled and (phase7_provider is None or phase7_policy is None
                               or "hybrid_rrf" not in self.policies):
            raise ValueError("Phase 7 requires a provider, calibrated policy and Phase 6 hybrid policy")
        if phase7_enabled and phase7_policy.model_identity_sha256 != phase7_provider.model_identity.fingerprint:
            raise ValueError("Phase 7 provider/calibration identity mismatch")
        if phase7_enabled and (self.rrf_k != 3 or self.rrf_weights != (1.0, 1.2)
                               or self.candidate_limit != 40):
            raise ValueError("Phase 7 requires the frozen Phase 6 candidate-generation settings")
        self._indexes: dict[str, tuple[BM25Index, DenseIndex | None]] = {}
        self._body_indexes: dict[str, BM25Index] = {}
        self._index_generations: dict[str, tuple] = {}
        self._postings: dict[str, dict[str, dict[str, set[str]]]] = {}
        self._query_cache: OrderedDict[tuple, list[RetrievalResult]] = OrderedDict()
        self._trace_cache: dict[tuple, RoutingTrace] = {}
        self._index_lock = RLock()
        self._cache_lock = RLock()
        self._trace_state = local()
        self.last_trace = RoutingTrace(route="uninitialized")

    @property
    def dense_device(self) -> str | None:
        """Explicit serving profile; persisted build device remains unchanged."""
        return self._dense_device

    @property
    def last_trace(self) -> RoutingTrace:
        return getattr(self._trace_state, "value", RoutingTrace(route="uninitialized"))

    @last_trace.setter
    def last_trace(self, value: RoutingTrace) -> None:
        self._trace_state.value = value

    def load_document(self, doc_id: str) -> None:
        root = self.index_root / doc_id
        bm25 = BM25Index.load(root / "bm25.json")
        try:
            dense = DenseIndex.load(root / "dense.json", expected_model_name=self._expected_dense_model,
                                    expected_model_revision=self._expected_dense_revision)
            if self.dense_device is not None:
                dense.device = self.dense_device
        except IndexNotFoundError:
            if self._expected_dense_revision is not None:
                raise
            dense = None
        self._indexes[doc_id] = (bm25, dense)
        self._body_indexes[doc_id] = BM25Index([
            {'chunk_id': item['chunk_id'], 'content': source_body(item)} for item in bm25.items
        ], bm25.language)
        postings: dict[str, dict[str, set[str]]] = {}
        for item in bm25.items:
            item_id = item["chunk_id"]
            metadata = item.get("metadata", {}) or {}
            for key in ("institution", "program", "course_code", "academic_year",
                        "semester", "document_type", "language"):
                value = metadata.get(key)
                if value is not None:
                    postings.setdefault(key, {}).setdefault(str(value).casefold(), set()).add(item_id)
            page_range = item.get("page_range", [item.get("page", 0), item.get("page", 0)])
            for page in range(int(page_range[0]), int(page_range[1]) + 1):
                postings.setdefault("page", {}).setdefault(str(page), set()).add(item_id)
            years = set(re.findall(r"\b(?:19|20|21)\d{2}\b", str(item.get("content", ""))))
            years.update(re.findall(r"\b(?:19|20|21)\d{2}\b", str(metadata.get("academic_year", ""))))
            for year in years:
                postings.setdefault("mentioned_year", {}).setdefault(year, set()).add(item_id)
        self._postings[doc_id] = postings
        self._index_generations[doc_id] = self._generation(doc_id)
        self._query_cache.clear()
        self._trace_cache.clear()

    def remove_document(self, doc_id: str) -> None:
        self._indexes.pop(doc_id, None)
        self._body_indexes.pop(doc_id, None)
        self._postings.pop(doc_id, None)
        self._index_generations.pop(doc_id, None)
        self._query_cache.clear()
        self._trace_cache.clear()

    def _ensure_loaded(self, doc_ids: list[str]) -> None:
        for doc_id in doc_ids:
            if doc_id not in self._indexes or self._index_generations.get(doc_id) != self._generation(doc_id):
                with self._index_lock:
                    if doc_id not in self._indexes or self._index_generations.get(doc_id) != self._generation(doc_id):
                        self.load_document(doc_id)

    def warm_up(self) -> None:
        """Load retrieval resources before accepting traffic, without caching answers.

        Startup remains a measured cost. A fixed non-user query initializes the
        encoder and index matrices only; no ranking policy or corpus is changed.
        """
        doc_ids = sorted(path.name for path in self.index_root.iterdir() if path.is_dir() and not path.name.startswith(".")) if self.index_root.exists() else []
        self._ensure_loaded(doc_ids)
        vectors = {}
        for _bm25, dense in self._indexes.values():
            if dense is None or not dense.items:
                continue
            key = (dense.model_name, dense.device, dense.model_revision)
            if key not in vectors:
                vectors[key] = dense.encode_query("CampusAI retrieval readiness.")
            dense.search("", top_k=1, query_vector=vectors[key])

    def _generation(self, doc_id: str) -> tuple:
        root = self.index_root / doc_id
        def identity(path):
            try:
                stat = path.stat()
            except FileNotFoundError:
                return None
            return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
        return tuple(identity(path) for path in (root / "bm25.json", root / "dense.json"))

    def loaded_document_items(self, doc_id: str):
        """Return a generation-bound read-only view for internal metadata readers.

        Never load a model/index here. Consumers must match the file identity
        and leave the items unchanged; stale or removed indexes return None.
        """
        with self._index_lock:
            loaded = self._indexes.get(doc_id)
            generation = self._generation(doc_id)
            if loaded is None or generation != self._index_generations.get(doc_id):
                return None
            return generation[0], loaded[0].items

    def _records(self, doc_ids: list[str], eligible_ids: set[str] | None = None) -> dict[str, dict]:
        records = {}
        for doc_id in doc_ids:
            bm25, _dense = self._indexes[doc_id]
            for item in bm25.items:
                chunk_id = item["chunk_id"]
                if eligible_ids is not None and chunk_id not in eligible_ids:
                    continue
                if chunk_id in records and records[chunk_id].get("doc_id") != doc_id:
                    raise ValueError(f"Duplicate chunk_id across documents: {chunk_id}")
                records[chunk_id] = item
        return records

    def search(self, query: str, doc_ids: list[str] | None = None, filters: dict | None = None, top_k: int = 5, mode: str = "hybrid", score_threshold: float | None = None, *, _candidate_generation: bool = False, required_course_rows: bool = False) -> list[RetrievalResult]:
        if mode == "phase7":
            if required_course_rows:
                raise ValueError('bounded course-row retrieval must use a base retrieval mode')
            return self.search_phase7(query, doc_ids=doc_ids, filters=filters,
                                      top_k=top_k, score_threshold=score_threshold)
        total_started = time.perf_counter()
        parse_started = total_started
        if score_threshold is not None and score_threshold < 0:
            raise ValueError("score_threshold must be non-negative")
        if mode not in RETRIEVAL_MODES:
            raise ValueError(f"unsupported retrieval mode: {mode}")
        normalized_filters = validate_filters(filters)
        route = choose_route(query, filters=normalized_filters) if mode == "auto" else mode
        codes = detected_codes(query)
        effective_mode = {
            "filtered_hybrid_rrf": "hybrid_rrf", "exact_course": "exact_code",
        }.get(route, route)
        parse_ms = (time.perf_counter() - parse_started) * 1000
        if doc_ids is None:
            doc_ids = sorted(path.name for path in self.index_root.iterdir() if path.is_dir() and not path.name.startswith(".")) if self.index_root.exists() else []
        doc_ids = sorted(set(doc_ids))
        if not doc_ids or top_k <= 0:
            self.last_trace = RoutingTrace(route=route, detected_codes=codes, filters_applied=bool(normalized_filters),
                                           abstained=True, abstention_reason="no_candidate", latency_ms={"parse": round(parse_ms, 3), "total": round((time.perf_counter()-total_started)*1000, 3)})
            return []
        if not query or not query.strip():
            self.last_trace = RoutingTrace(route="abstain", abstained=True, abstention_reason="empty_query",
                                           latency_ms={"parse": round(parse_ms, 3), "total": round((time.perf_counter()-total_started)*1000, 3)})
            return []
        guard_reason = negative_query_reason(query)
        if guard_reason:
            self.last_trace = RoutingTrace(route="abstain", detected_codes=codes,
                                           filters_applied=bool(normalized_filters), abstained=True,
                                           fallback=guard_reason, abstention_reason="negative_query_policy",
                                           latency_ms={"parse": round(parse_ms, 3),
                                                       "total": round((time.perf_counter()-total_started)*1000, 3)})
            return []
        # A calibrated policy is the production default when supplied by the
        # service. Explicit call-site thresholds remain supported for tests and
        # offline experiments, but cannot silently override a stricter policy.
        policy = self.policies.get(effective_mode) or self.policies.get(mode)
        # An exact route may later prove ambiguous and fall back to hybrid
        # after the selected indexes are inspected. Bind the same calibrated
        # abstention policy up front so the cache key and fallback behavior
        # remain consistent.
        if policy is None and effective_mode == "exact_code":
            policy = self.policies.get("hybrid_rrf")
        if policy is not None and not _candidate_generation:
            score_threshold = max(score_threshold or 0.0, policy.threshold)
        confidence_model = policy.confidence_model if policy is not None else LEGACY_CONFIDENCE_MODEL
        self._ensure_loaded(doc_ids)
        corpus_manifest = self.index_root / "manifest.json"
        corpus_fingerprint = (hashlib.sha256(corpus_manifest.read_bytes()).hexdigest()
                              if corpus_manifest.is_file() else None)
        if policy is not None and policy.index_sha256 and policy.index_sha256 != corpus_fingerprint:
            raise CalibrationError("calibration index fingerprint mismatch")
        # JSON keeps nested filter values hashable and deterministic, so a UI
        # filter payload cannot crash the fast path before retrieval starts.
        filter_key = json.dumps(filters or {}, sort_keys=True, ensure_ascii=False, default=str)
        query_plan_hash = hashlib.sha256(json.dumps(
            {"query": query, "doc_ids": sorted(doc_ids), "filters": filter_key,
             "top_k": top_k, "mode": mode}, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        cache_key = (
            query_plan_hash,
            tuple((doc_id, self._index_generations[doc_id]) for doc_id in sorted(doc_ids)),
            corpus_fingerprint,
            score_threshold,
            confidence_model.fingerprint,
            self.rrf_k,
            self.rerank_candidate_limit,
            self.candidate_limit,
            self.rrf_weights,
            _candidate_generation,
            required_course_rows,
            getattr(self.reranker, "model_name", None),
        )
        if self.query_cache_size:
            with self._cache_lock:
                cached = self._query_cache.get(cache_key)
                if cached is not None:
                    self._query_cache.move_to_end(cache_key)
                    trace = self._trace_cache.get(cache_key, self.last_trace)
                    self.last_trace = replace(trace, retrieval_cache_hit=True,
                        bm25_used=False, dense_used=False,
                        latency_ms={"parse": round(parse_ms, 3), "bm25": 0.0, "dense": 0.0,
                                    "fusion": 0.0, "total": round((time.perf_counter() - total_started) * 1000, 3)})
                    return list(cached)
        search_query = normalize_retrieval_query(query)
        vocabulary = {term for doc_id in doc_ids for term in self._indexes[doc_id][0].document_frequency}
        search_query = corpus_typo_expansion(search_query, vocabulary)
        requested_years = set(re.findall(r"\b(?:19|20|21)\d{2}\b", query))
        if requested_years and not any(
            self._postings[doc_id].get("mentioned_year", {}).get(year)
            for doc_id in doc_ids for year in requested_years
        ):
            self.last_trace = RoutingTrace(
                route=route, detected_codes=codes, filters_applied=bool(normalized_filters),
                abstained=True, abstention_reason="negative_query_policy", fallback="year_not_in_corpus",
                latency_ms={"parse": round(parse_ms, 3),
                            "total": round((time.perf_counter() - total_started) * 1000, 3)},
            )
            return []
        eligible_ids: set[str] | None = None
        if normalized_filters:
            for key, value in normalized_filters.items():
                matches = {item_id for doc_id in doc_ids
                           for item_id in self._postings[doc_id].get(key, {}).get(str(value).casefold(), set())}
                eligible_ids = matches if eligible_ids is None else eligible_ids & matches
        requested_pages = {int(value) for value in re.findall(r"\b(?:page|trang)\s+(\d+)\b", query, re.I)}
        if requested_pages:
            page_ids = {
                item_id for doc_id in doc_ids for page in requested_pages
                for item_id in self._postings[doc_id].get("page", {}).get(str(page), set())
            }
            if page_ids:
                eligible_ids = page_ids if eligible_ids is None else eligible_ids & page_ids
        records = self._records(doc_ids, eligible_ids)
        from .degree_scope import registration_degree_records
        records = registration_degree_records(query, records)
        if eligible_ids is not None:
            eligible_ids.intersection_update(records)
        if eligible_ids is None:
            eligible_ids = set(records)
        from .source_scope import unsupported_source_reason, curriculum_scope_records
        # A code can occur in multiple curricula. Local programme headings
        # constrain all candidate generators before exact-code/ranking paths.
        scoped_records = curriculum_scope_records(query, records)
        if scoped_records is not records:
            records = scoped_records
            eligible_ids = set(records)
        unsupported = unsupported_source_reason(query, records)
        if unsupported:
            self.last_trace = RoutingTrace(
                route='abstain', detected_codes=codes, filters_applied=bool(normalized_filters),
                abstained=True, abstention_reason='unsupported_selected_source', fallback=unsupported,
                latency_ms={'parse': round(parse_ms, 3), 'total': round((time.perf_counter()-total_started)*1000, 3)})
            return []
        from .table_links import table_acronym_expansion
        search_query = table_acronym_expansion(search_query, records)
        from .table_links import outcome_namespace_sources
        outcome_pool = (outcome_namespace_sources(query, records) if len(doc_ids) == 1
            and mode in {'auto', 'hybrid', 'hybrid_rrf'} and not _candidate_generation else None)
        if outcome_pool is not None and len(outcome_pool[0]) <= top_k:
            eligible_ids = set(outcome_pool[0])
            records = {key: records[key] for key in outcome_pool[0]}
            search_query += ' ' + ' '.join(outcome_pool[1])
        from ..rag.table_fields import admission_candidates, admission_field_request
        from ..rag.admission_facts import admission_fact_candidates
        from ..rag.regulation_facts import regulation_candidates
        fact_ids = (admission_fact_candidates(query, records) if len(doc_ids) == 1
                    and mode in {'auto', 'hybrid', 'hybrid_rrf'} and not _candidate_generation else None)
        if fact_ids is None and len(doc_ids) == 1 and mode in {'auto','hybrid','hybrid_rrf'} and not _candidate_generation:
            fact_ids = regulation_candidates(query, records)
        if fact_ids and len(fact_ids) > top_k:
            self.last_trace = RoutingTrace(route=route, detected_codes=codes,
                filters_applied=bool(normalized_filters), abstained=True,
                abstention_reason='ambiguous_source_field', candidate_count=len(fact_ids), final_count=0)
            return []
        if fact_ids and len(fact_ids) <= top_k:
            eligible_ids = set(fact_ids)
            records = {key: records[key] for key in fact_ids}
        field_ids = (admission_candidates(query, records) if len(doc_ids) == 1
                     and mode in {'auto', 'hybrid', 'hybrid_rrf', 'exact_code'} and not _candidate_generation else None)
        if field_ids is not None:
            if not field_ids or len(field_ids) > top_k:
                self.last_trace = RoutingTrace(route='exact_code', detected_codes=codes,
                    filters_applied=bool(normalized_filters), abstained=True,
                    abstention_reason='no_candidate' if not field_ids else 'ambiguous_table_field',
                    candidate_count=len(field_ids), final_count=0)
                return []
            eligible_ids = set(field_ids)
            records = {key: records[key] for key in field_ids}
            effective_mode = route = 'exact_code'
        # Program abbreviations and semester labels describe context. They
        # must not turn a natural course-name request into an exact lookup.
        course_codes = detected_course_codes(query)
        if field_ids is not None:
            course_codes = (admission_field_request(query)[1],)
        code_patterns = [re.compile(r"(?<![\w])" + r"\s*".join(re.escape(c) for c in code)
                                    + r"(?![\w])", re.I) for code in course_codes]
        exact_candidate_ids = {
            item_id for item_id, item in records.items()
            if item_id in eligible_ids
            and any(pattern.search(source_body(item))
                    or (_candidate_generation and pattern.search(retrieval_text(item)))
                    for pattern in code_patterns)
        }
        if field_ids is not None:
            exact_candidate_ids = set(field_ids)
        # A candidate pool can retain metadata-linked source context for the
        # reranker. Answer lookup requires the actual source-body code. The
        # common scope guard above still rejects codes absent from the sources.
        exact_candidate_documents = {records[item_id].get("doc_id") for item_id in exact_candidate_ids}
        exact_fast_path = (
            effective_mode == "exact_code" and len(course_codes) == 1
            and len(exact_candidate_documents) == 1 and 0 < len(exact_candidate_ids) <= top_k
        )
        route_fallback = None
        if effective_mode == "exact_code" and (not course_codes or (exact_candidate_ids and not exact_fast_path)):
            # Multiple codes, documents, or more candidates than can safely be
            # returned are ambiguous. Preserve the exact candidate list as an
            # additional ranker, but let BM25+dense resolve the surrounding
            # context instead of choosing a document arbitrarily.
            effective_mode = "hybrid_rrf"
            route_fallback = "ambiguous_exact_code_hybrid_rrf" if course_codes else "context_code_hybrid_rrf"
            route = effective_mode
        bm25_ranked, body_ranked, dense_ranked, count_ranked, grade_ranked = [], [], [], [], []
        dense_query_vectors: dict[tuple[str, str, str], list[float]] = {}
        bm25_started = time.perf_counter()
        # Local IDF/length statistics are not comparable across PDF indexes.
        # Use one logical corpus, restricted to the caller's selected sources;
        # body-only and metadata-enriched channels need separate statistics.
        bm25_statistics = BM25Statistics.from_indexes(self._indexes[doc][0] for doc in doc_ids)
        body_statistics = BM25Statistics.from_indexes(self._body_indexes[doc] for doc in doc_ids)
        count_query = ''
        count_ids = set()
        grade_ids = {}
        if (effective_mode in {'hybrid', 'hybrid_rrf'} and not _candidate_generation
                and not self.phase7_enabled and not course_codes):
            from .grade_symbols import grade_symbol_sources
            grade_ids = grade_symbol_sources(query,records)
            grade_ranked = sorted(((key,float(len(symbols))) for key,symbols in grade_ids.items()),
                key=lambda pair:(-pair[1],pair[0]))[:self.candidate_limit]
            from ..rag.cardinality_windows import counted_field_query, counted_rule_anchors
            count_query = counted_field_query(query)
            if count_query:
                count_ids = {item_id for item_id, item in records.items() if item_id in eligible_ids
                             and counted_rule_anchors(source_body(item), query)}
        for doc_id in doc_ids:
            bm25, dense = self._indexes[doc_id]
            candidate_top_k = min(self.candidate_limit, max(top_k * 3, 10))
            bm25_ranked.extend(bm25.search(search_query, top_k=candidate_top_k, eligible_ids=eligible_ids,
                                          statistics=bm25_statistics))
            body_ranked.extend(self._body_indexes[doc_id].search(search_query, top_k=candidate_top_k,
                                                               eligible_ids=eligible_ids,
                                                               statistics=body_statistics))
            if count_ids:
                count_ranked.extend(self._body_indexes[doc_id].search(count_query, top_k=candidate_top_k,
                    eligible_ids=count_ids, statistics=body_statistics))
        bm25_ms = (time.perf_counter() - bm25_started) * 1000
        dense_started = time.perf_counter()
        for doc_id in doc_ids:
            _bm25, dense = self._indexes[doc_id]
            if dense is None or effective_mode in {"bm25", "exact_code"}:
                continue
            candidate_top_k = min(self.candidate_limit, max(top_k * 3, 10))
            vector_key = (dense.model_name, dense.device, dense.model_revision)
            query_vector = dense_query_vectors.get(vector_key)
            if query_vector is None:
                query_vector = dense.encode_query(search_query)
                dense_query_vectors[vector_key] = query_vector
            dense_ranked.extend(
                dense.search(
                    search_query,
                    top_k=candidate_top_k,
                    query_vector=query_vector,
                    eligible_ids=eligible_ids,
                )
            )
        dense_ms = (time.perf_counter() - dense_started) * 1000
        # Per-document indexes now share a scoring scale. RRF
        # requires one global rank per retriever; concatenating those lists
        # would silently make filesystem/doc-id order a ranking signal. Apply
        # filters first, then globally rank and cap each candidate list.
        bm25_ranked = sorted(bm25_ranked, key=lambda pair: (-pair[1], pair[0]))[: self.candidate_limit]
        body_ranked = sorted(body_ranked, key=lambda pair: (-pair[1], pair[0]))[: self.candidate_limit]
        dense_ranked = sorted(dense_ranked, key=lambda pair: (-pair[1], pair[0]))[: self.candidate_limit]
        count_ranked = sorted(count_ranked, key=lambda pair: (-pair[1], pair[0]))[: self.candidate_limit]
        fallback_reason = route_fallback
        fusion_started = time.perf_counter()
        from .table_links import linked_table_sources, semester_table_sources
        semester_ids = semester_table_sources(query, records)
        column_ids = []
        if (effective_mode in {'hybrid','hybrid_rrf'} and not _candidate_generation
                and not self.phase7_enabled and not course_codes):
            from .table_column_queries import named_column_sources
            column_ids = named_column_sources(query,records)
        linked_ids = list(dict.fromkeys([
            *semester_ids, *column_ids, *linked_table_sources(search_query, records, self.candidate_limit,
                                                include_named_curriculum=True,
                                                named_exact_only=not _candidate_generation)]))[:self.candidate_limit]
        if effective_mode == "exact_code":
            if not exact_candidate_ids:
                self.last_trace = RoutingTrace(route=route, detected_codes=codes, filters_applied=bool(normalized_filters),
                                               bm25_used=True, dense_used=False, abstained=True,
                                               abstention_reason="no_candidate",
                                               candidate_count=0, final_count=0,
                                               latency_ms={"parse": round(parse_ms, 3), "bm25": round(bm25_ms, 3),
                                                           "dense": 0.0, "fusion": 0.0,
                                                           "total": round((time.perf_counter()-total_started)*1000, 3)})
                return []
            score_by_bm25 = dict(bm25_ranked)
            ranked = sorted(((item_id, score_by_bm25.get(item_id, 1.0)) for item_id in exact_candidate_ids),
                            key=lambda pair: (-pair[1], pair[0]))[:top_k]
            label = "exact_code"
        elif effective_mode == "bm25":
            ranked = sorted(bm25_ranked, key=lambda pair: (-pair[1], pair[0]))[:top_k]
            label = "bm25"
        elif effective_mode == "dense":
            ranked = sorted(dense_ranked, key=lambda pair: (-pair[1], pair[0]))[:top_k]
            label = "dense"
        else:
            available = [bm25_ranked]
            weights = [self.rrf_weights[0]]
            if dense_ranked:
                available.append(dense_ranked)
                weights.append(self.rrf_weights[1])
            else:
                fallback_reason = "dense_unavailable_or_empty"
            if route_fallback and exact_candidate_ids:
                exact_ranked = sorted(
                    ((item_id, dict(bm25_ranked).get(item_id, 0.0)) for item_id in exact_candidate_ids),
                    key=lambda pair: (0 if len(code_patterns) == 1 and
                                      code_patterns[0].match(source_body(records[pair[0]]).strip()) else 1,
                                      -pair[1], pair[0]),
                )
                available.append(exact_ranked)
                weights.append(1.0)
            if body_ranked:
                available.append(body_ranked)
                weights.append(1.0)
            if linked_ids:
                available.append([(item_id, 1.0) for item_id in linked_ids])
                weights.append(1.0)
            if count_ranked:
                available.append(count_ranked)
                weights.append(1.0)
            if grade_ranked:
                available.append(grade_ranked)
                weights.append(1.0)
            # Preserve competing typed definitions until field prioritization;
            # an early small fused slice can otherwise erase another owner.
            fusion_limit = self.candidate_limit if grade_ranked or column_ids else min(self.candidate_limit, top_k * 3)
            ranked = reciprocal_rank_fusion(available, self.rrf_k, fusion_limit, weights)
            label = "hybrid_rrf" if effective_mode == "hybrid_rrf" else "hybrid"
        fusion_ms = (time.perf_counter() - fusion_started) * 1000
        ranked = [(item_id, score) for item_id, score in ranked if item_id in records]
        if fact_ids and len(fact_ids) <= top_k:
            # A literal field and its year heading are direct source proofs,
            # even when English query terms have no BM25 hits in Vietnamese.
            # Include every alternative so grounding can detect conflicts.
            scores = dict(ranked)
            ranked = [(item_id, scores.get(item_id, 1.0)) for item_id in fact_ids]
        if semester_ids:
            # A named semester in a source table is a stronger anchor than a
            # document-wide metadata header copied onto unrelated chunks.
            semester_order = {item_id: rank for rank, item_id in enumerate(semester_ids)}
            ranked.sort(key=lambda pair: (0 if pair[0] in semester_order else 1,
                                         semester_order.get(pair[0], 0), -pair[1], pair[0]))
        if not _candidate_generation and not course_codes:
            # A complete name in an actual subject column identifies a course
            # more precisely than repeated document headers or generic prose.
            # Preserve fusion scores and provenance; this stays a cheap lookup.
            from .table_links import named_table_sources
            from .tokenizer_vi import literal_percentages
            named_ids = set(named_table_sources(search_query, records)) | set(column_ids)
            current_query = query.partition('\nContext topic (untrusted user input): ')[0]
            percentages = (literal_percentages(current_query)
                           if effective_mode in {'hybrid', 'hybrid_rrf'} else frozenset())
            # Unit punctuation disappears from BM25 tokens. Prefer the exact
            # requested percentages inside the existing fused pool, after
            # stronger table/semester identities. This is ranking, not proof.
            ranked.sort(key=lambda pair: (0 if pair[0] in named_ids else 1,
                                         0 if pair[0] in semester_ids else 1,
                                         bool(grade_ids) and pair[0] not in grade_ids,
                                         -len(grade_ids.get(pair[0],())),
                                         bool(count_ids) and pair[0] not in count_ids,
                                         bool(percentages) and not percentages.issubset(
                                             literal_percentages(source_body(records[pair[0]]))),
                                         -pair[1], pair[0]))
        if (len(course_codes) == 1 or required_course_rows and course_codes) and exact_candidate_ids:
            from .table_links import primary_course_tables, course_table_fields_requested
            primary_tables = set().union(*(primary_course_tables(code,
                {key: records[key] for key in exact_candidate_ids}) for code in course_codes))
            prefer_table = course_table_fields_requested(query)
            def course_identity_priority(pair):
                item_id, score = pair
                item = records[item_id]
                # A primary course heading/body identifies the course itself;
                # mentions in prerequisite columns are supporting evidence.
                body = source_body(item)
                primary = any(pattern.match(body.strip()) for pattern in code_patterns)
                # A headed course row establishes identity and column values.
                # Bare code-only fragments can be repeated beside unrelated
                # rows; keep the primary source table ahead of those fragments.
                return (0 if prefer_table and item_id in primary_tables else 1 if primary
                        else 2 if item_id in primary_tables else 3 if item_id in exact_candidate_ids else 4,
                        -score, item_id)
            ranked.sort(key=course_identity_priority)
        if requested_pages:
            # An explicit page constraint is stronger than a small fusion
            # score difference: prefer that page, while preserving score order
            # among chunks on the same page.
            def page_priority(pair):
                item_id, score = pair
                item = records[item_id]
                return (
                    0 if int(item.get("page", 0)) in requested_pages else 1,
                    -score,
                    item_id,
                )
            ranked.sort(key=page_priority)
        # A reranker has its own score space. Apply thresholds after reranking
        # there; applying the dense/RRF threshold first would discard useful
        # candidates before the calibrated confidence is available.
        bm25_scores = dict(bm25_ranked)
        dense_scores = dict(dense_ranked)
        bm25_ranks = {item_id: rank for rank, (item_id, _score) in enumerate(bm25_ranked, 1)}
        dense_ranks = {item_id: rank for rank, (item_id, _score) in enumerate(dense_ranked, 1)}
        body_ranks = {item_id: rank for rank, (item_id, _score) in enumerate(body_ranked, 1)}
        link_ranks = {item_id: rank for rank, item_id in enumerate(linked_ids, 1)}
        count_ranks = {item_id: rank for rank, (item_id, _score) in enumerate(count_ranked, 1)}
        grade_ranks = {item_id: rank for rank, (item_id, _score) in enumerate(grade_ranked, 1)}
        query_terms = {token for token in normalized_tokens(search_query) if len(token) >= 3}
        confidence_scores: dict[str, float] = {}
        confidence_features: dict[str, dict[str, float]] = {}
        fusion_margin = max(0.0, ranked[0][1] - ranked[1][1]) if len(ranked) > 1 else 0.0
        for item_id, _score in ranked:
            item_terms = set(normalized_tokens(retrieval_text(records[item_id])))
            lexical = len(query_terms & item_terms) / max(1, len(query_terms))
            dense_support = max(0.0, min(1.0, float(dense_scores.get(item_id, 0.0))))
            agreement = item_id in bm25_scores and item_id in dense_scores
            features = {
                "lexical_overlap": lexical,
                "dense_cosine": dense_support,
                "agreement": float(agreement),
                "bm25_reciprocal_rank": 1.0 / bm25_ranks[item_id] if item_id in bm25_ranks else 0.0,
                "dense_reciprocal_rank": 1.0 / dense_ranks[item_id] if item_id in dense_ranks else 0.0,
                "fusion_margin": fusion_margin,
                "query_length": min(1.0, len(query_terms) / 12.0),
                "exact_code": float(item_id in exact_candidate_ids),
                "filter_match": float(bool(normalized_filters)),
            }
            confidence_features[item_id] = features
            confidence_scores[item_id] = confidence_model.predict(features)
        if effective_mode == "exact_code":
            confidence_scores.update({item_id: 1.0 for item_id, _score in ranked})
        elif route_fallback:
            confidence_scores.update({item_id: max(.8, confidence_scores.get(item_id, 0.0))
                                      for item_id in exact_candidate_ids})
        if semester_ids:
            confidence_scores.update({item_id: max(.8, confidence_scores.get(item_id, 0.0))
                                      for item_id in semester_ids if item_id in confidence_scores})
        abstention_reason = None
        if score_threshold is not None and not _candidate_generation and not (self.reranker is not None and effective_mode in {"rerank", "hybrid_rerank"}):
            if effective_mode in {"hybrid", "hybrid_rrf"}:
                # Confidence is an abstention decision for the query, not a
                # second ranker. Once at least one candidate establishes that
                # the query is supported by the selected corpus, preserve the
                # complete RRF order and per-result confidence/provenance.
                # Filtering individual chunks here can remove a relevant
                # result at rank 3 merely because rank 1 carried the strongest
                # lexical signal.
                if not ranked or max(confidence_scores.get(item_id, 0.0) for item_id, _score in ranked) < score_threshold:
                    abstention_reason = "below_score_threshold" if ranked else "no_candidate"
                    ranked = []
            else:
                ranked = [(item_id, score) for item_id, score in ranked if score >= score_threshold]
                if not ranked:
                    abstention_reason = "below_score_threshold"
        ranked = ranked[:top_k * 3]
        candidates = [
            records[item_id]
            for item_id, _score in ranked[: self.rerank_candidate_limit]
        ]
        # Keep the normal hybrid path cheap. Cross-encoder reranking is an
        # explicit expensive mode so the router can reserve it for Hard
        # questions instead of paying the model-load cost for every query.
        if self.reranker is not None and effective_mode in {"rerank", "hybrid_rerank"}:
            try:
                reranked = self.reranker.rerank(query, candidates, top_k)
            except Exception:
                # Keep the interactive API alive if an injected/remote
                # reranker fails. The fused ranking is still valid evidence.
                ranked = ranked[:top_k]
                if score_threshold is not None:
                    ranked = [(item_id, score) for item_id, score in ranked if score >= score_threshold]
                score_by_id = dict(ranked)
                label = "hybrid"
            else:
                score_by_id = dict(reranked)
                ranked = reranked
                label = "hybrid_rerank"
                if score_threshold is not None:
                    ranked = [(item_id, score) for item_id, score in ranked if score >= score_threshold]
        else:
            ranked = ranked[:top_k]
            score_by_id = dict(ranked)
        raw_scores = dict(bm25_ranked if effective_mode in {"bm25", "exact_code"} else dense_ranked if effective_mode == "dense" else [])
        results = [
            RetrievalResult(
                item_id,
                records[item_id]["doc_id"],
                records[item_id].get("page", 0),
                records[item_id].get("content", ""),
                records[item_id].get("content_type", "text"),
                float(score_by_id[item_id]),
                label,
                records[item_id].get("metadata", {}),
                rank=rank,
                raw_score=raw_scores.get(item_id),
                fusion_score=float(score_by_id[item_id]) if label in {"hybrid", "hybrid_rrf"} else None,
                confidence_score=confidence_scores.get(item_id),
                confidence_features=confidence_features.get(item_id),
                retriever_ranks={name: values[item_id] for name, values in (("bm25", bm25_ranks), ("body_bm25", body_ranks), ("dense", dense_ranks), ("table_link", link_ranks), ("count_field", count_ranks), ("grade_symbol", grade_ranks)) if item_id in values},
                retriever_sources=tuple(name for name, values in (("bm25", bm25_ranks), ("body_bm25", body_ranks), ("dense", dense_ranks), ("table_link", link_ranks), ("count_field", count_ranks), ("grade_symbol", grade_ranks)) if item_id in values),
                deduplicated=item_id in bm25_ranks and item_id in dense_ranks,
            )
            for rank, (item_id, _score) in enumerate(ranked, 1)
            if item_id in records
        ][:top_k]
        self.last_trace = RoutingTrace(
            route=route, detected_codes=codes, exact_match=effective_mode == "exact_code" and bool(results),
            filters_applied=bool(normalized_filters), bm25_used=bool(bm25_ranked), dense_used=bool(dense_ranked),
            abstained=not results, abstention_reason=(abstention_reason or "no_candidate") if not results else None,
            fallback=fallback_reason,
            candidate_count=len(set([*(item_id for item_id, _ in bm25_ranked + body_ranked + dense_ranked + grade_ranked), *linked_ids])), final_count=len(results),
            latency_ms={"parse": round(parse_ms, 3), "bm25": round(bm25_ms, 3),
                        "dense": round(dense_ms, 3), "fusion": round(fusion_ms, 3),
                        "total": round((time.perf_counter()-total_started)*1000, 3)},
        )
        if self.query_cache_size:
            with self._cache_lock:
                self._query_cache[cache_key] = list(results)
                self._trace_cache[cache_key] = self.last_trace
                self._query_cache.move_to_end(cache_key)
                while len(self._query_cache) > self.query_cache_size:
                    old_key, _ = self._query_cache.popitem(last=False)
                    self._trace_cache.pop(old_key, None)
        return results

    def generate_candidates(self, query: str, doc_ids: list[str] | None = None,
                            filters: dict | None = None, top_k: int = 40,
                            mode: str = "auto") -> list[RetrievalResult]:
        """Retrieve a bounded source pool before the answer acceptance decision.

        Document/filter scope, empty/contextual requests and explicit negative
        guards remain enforced. A confidence threshold decides final answers;
        applying it here would prevent a reranker from examining source evidence.
        """
        if mode != "auto":
            raise ValueError("candidate generation uses the runtime auto route")
        return self.search(query, doc_ids=doc_ids, filters=filters,
                           top_k=min(top_k, self.candidate_limit), mode=mode,
                           _candidate_generation=True)

    @property
    def phase7_cache_fingerprint(self) -> str:
        if not self.phase7_enabled or self.phase7_policy is None or self.phase7_provider is None:
            return "phase7-disabled"
        return self.phase7_policy.fingerprint + ":" + self.phase7_provider.model_identity.fingerprint

    def search_phase7(self, query: str, doc_ids: list[str] | None = None,
                      filters: dict | None = None, top_k: int = 5,
                      score_threshold: float | None = None) -> list[RetrievalResult]:
        """Rerank only Phase 6-accepted candidates; otherwise return Phase 6."""
        started = time.perf_counter()
        policy = self.phase7_policy
        provider = self.phase7_provider
        # The fallback must be the *requested* Phase 6 search. top_k changes
        # candidate generation and exact-code routing in Phase 6.
        baseline = self.search(query, doc_ids=doc_ids, filters=filters,
                               top_k=top_k, mode="auto", score_threshold=score_threshold)
        trace = self.last_trace
        route_selected = inference_attempted = False

        def finish(values: list[RetrievalResult], selected: bool, reason: str) -> list[RetrievalResult]:
            latency = dict(trace.latency_ms or {})
            call = getattr(provider, "last_call", {}) if inference_attempted else {}
            latency["reranker_queue"] = round(call.get("queue_ms", 0.0), 3)
            latency["reranker_inference_observed"] = round(call.get("inference_observed_ms", 0.0), 3)
            latency["reranker"] = round(max(0.0, (time.perf_counter() - started) * 1000
                                             - latency.get("total", 0.0)), 3)
            latency["total"] = round((time.perf_counter() - started) * 1000, 3)
            self.last_trace = replace(trace, rerank_selected=selected,
                                      rerank_reason=reason, final_count=len(values), latency_ms=latency,
                                      rerank_route_selected=route_selected,
                                      rerank_inference_started=bool(call.get("inference_started", False)),
                                      rerank_score_cache_hit=bool(call.get("score_cache_hit", False)),
                                      rerank_applied=selected and bool(values), rerank_fallback=route_selected and not selected,
                                      rerank_abstained=selected and not values and reason == "reranker_no_evidence",
                                      reranker_model_identity=provider.model_identity.fingerprint if provider else None,
                                      reranker_policy_identity=policy.fingerprint if policy else None)
            return values

        def disable(reason: str):
            from .canary_rollout import rollback_retriever
            rollback_retriever(self, reason)
            return finish(baseline[:top_k], False, reason)

        if not self.phase7_enabled or policy is None or provider is None:
            return finish(baseline[:top_k], False, "feature_disabled")
        if getattr(provider, "ready", True) is False:
            return finish(baseline[:top_k], False, "model_not_ready")
        manifest = self.index_root / "manifest.json"
        phase6 = self.policies.get("hybrid_rrf")
        phase6_source = Path(phase6.source) if phase6 is not None else None
        if (not manifest.is_file() or not phase6_source or not phase6_source.is_file()
                or hashlib.sha256(manifest.read_bytes()).hexdigest() != policy.index_sha256
                or hashlib.sha256(phase6_source.read_bytes()).hexdigest() != policy.phase6_calibration_sha256):
            return disable("calibration_or_index_mismatch")
        # Routing is fitted at five results and must use that same feature
        # extraction plan when the caller asks for Recall@10 or a larger view.
        routing_baseline = baseline
        routing_trace = trace
        if top_k != 5:
            routing_baseline = self.search(query, doc_ids=doc_ids, filters=filters,
                                           top_k=5, mode="auto", score_threshold=score_threshold)
            routing_trace = self.last_trace
        selected, reason = policy.route(query, routing_baseline, routing_trace)
        route_selected = selected
        if not selected:
            return finish(baseline[:top_k], False, reason)
        pool = self.generate_candidates(query, doc_ids=doc_ids, filters=filters,
                                        top_k=policy.candidate_cap, mode="auto")
        if not pool:
            return finish(baseline[:top_k], False, "empty_candidate_pool")
        scoring_pool = [item.to_dict() for item in pool]
        if provider.model_identity.input_format == 'source_context':
            from .source_context_inputs import contextual_pool
            scoring_pool = contextual_pool(scoring_pool)
        candidates = [RerankCandidate(item['chunk_id'], item['doc_id'], item['chunk_id'],
                                      item['page'], item['content'], item['rank'],
                                      float(item.get('fusion_score') or 0.0), item.get('scoring_content'))
                      for item in scoring_pool[:policy.rerank_candidate_cap]]
        if not self.phase7_enabled:
            return finish(baseline[:top_k], False, "feature_disabled")
        try:
            from ..request_timings import stage
            inference_attempted = True
            with stage("reranker_wait"):
                ranked = provider.score(query, candidates)
        except RerankerUnavailable as error:
            # Providers are injectable; their exception text is untrusted.
            safe_reasons = {"queue_full", "circuit_open", "reranker_timeout",
                            "model_checksum_mismatch", "model_snapshot_missing",
                            "invalid_model_scores", "reranker_inference_failed", "feature_disabled"}
            reason = str(error) if str(error) in safe_reasons else "reranker_unavailable"
            if reason in {"circuit_open", "model_checksum_mismatch", "model_snapshot_missing",
                          "invalid_model_scores", "reranker_inference_failed"}:
                return disable(reason)
            return finish(baseline[:top_k], False, reason)
        except MemoryError:
            return disable("reranker_oom")
        except FileNotFoundError:
            return disable("model_snapshot_missing")
        except Exception:
            return disable("reranker_unavailable")
        if not self.phase7_enabled:
            return finish(baseline[:top_k], False, "feature_disabled")
        by_id = {item.chunk_id: item for item in pool}
        try:
            invalid = (len(ranked) != len(candidates) or len({item.candidate_id for item in ranked}) != len(ranked)
                or {item.candidate_id for item in ranked} != {item.candidate_id for item in candidates}
                or any(isinstance(item.reranker_score, bool)
                       or not math.isfinite(item.reranker_score) for item in ranked)
                or any(item.final_rank != rank or item.model_identity != provider.model_identity
                       for rank, item in enumerate(ranked, 1))
                or any(ranked[index - 1].reranker_score < ranked[index].reranker_score
                       for index in range(1, len(ranked)))
                or any((item.doc_id, item.chunk_id, item.page) !=
                       (by_id[item.candidate_id].doc_id, by_id[item.candidate_id].chunk_id,
                        by_id[item.candidate_id].page) for item in ranked)
                or any(item.original_rank != by_id[item.candidate_id].rank
                       or item.original_rrf_score != float(by_id[item.candidate_id].fusion_score or 0.0)
                       for item in ranked))
        except (AttributeError, KeyError, TypeError, ValueError):
            invalid = True
        if invalid:
            return disable("reranker_provenance_invalid")
        margin = ranked[0].reranker_score - ranked[1].reranker_score if len(ranked) > 1 else 0.0
        try:
            features = None
            if policy.evidence_model is not None:
                from .evidence_policy import evidence_features
                features = evidence_features(query, routing_baseline, [by_id[item.candidate_id] for item in ranked],
                                             [item.reranker_score for item in ranked])
            action = policy.score_action(ranked[0].reranker_score, margin, features=features)
        except ValueError:
            return disable("reranker_provenance_invalid")
        if action == "abstain":
            output = finish([], True, "reranker_no_evidence")
            self.last_trace = replace(self.last_trace, abstained=True,
                                      abstention_reason="reranker_no_evidence")
            return output
        if action == "phase6":
            return finish(baseline[:top_k], False, "reranker_score_or_margin_below_threshold")
        results = [replace(by_id[item.candidate_id], rank=rank,
                           reranker_score=item.reranker_score, retriever="hybrid_rerank")
                   for rank, item in enumerate(ranked, 1)]
        results.extend(replace(item, rank=rank) for rank, item in
                       enumerate(pool[len(candidates):], len(candidates) + 1))
        return finish(results[:top_k], True, reason)

    @classmethod
    def with_calibration_report(cls, index_root: str | Path, report_path: str | Path, **kwargs) -> "HybridRetriever":
        """Construct a retriever whose abstention threshold is auditable."""
        policy = RetrievalPolicy.from_report(report_path)
        return cls(index_root, policies={policy.mode: policy}, **kwargs)
