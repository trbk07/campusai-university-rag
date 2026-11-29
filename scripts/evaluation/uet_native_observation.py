"""Harness-only observation of unchanged UET inference; never a public API."""
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import asdict
import json
import time
from unittest.mock import patch

from campusai.llm import client
from campusai.rag import uet_answer, uet_evidence
from campusai.rag import uet_grounded
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval import uet
from campusai.request_timings import capture_request


_active = ContextVar('uet_native_observation', default=None)


@contextmanager
def observed_request():
    trace = {'retriever_calls': [], 'provider_attempts': []}
    token = _active.set(trace)
    try:
        with capture_request() as timings:
            trace['timings'] = timings
            yield trace
    finally:
        trace['total_questions'] = 1
        trace['total_provider_calls'] = len(trace['provider_attempts'])
        _active.reset(token)


def _observed(name, function, details=None):
    def call(*args, **kwargs):
        trace = _active.get()
        if trace is None:
            return function(*args, **kwargs)
        entry = {'stage': name}
        if details:
            details(entry, args, kwargs)
        started = time.perf_counter()
        try:
            result = function(*args, **kwargs)
            entry['result'] = deepcopy(result)
            return result
        except BaseException as error:
            # Exception strings/requests can contain credentials. Never record them.
            entry['error_type'] = type(error).__name__
            raise
        finally:
            entry['elapsed_seconds'] = time.perf_counter() - started
            if name in {'bm25', 'dense', 'fusion'}:
                trace['retriever_calls'].append(entry)
            elif name == 'provider_transport':
                trace['provider_attempts'].append(entry)
            else:
                if name in {'generation', 'validation'}:
                    trace.setdefault(name + '_attempts', []).append(entry)
                trace[name] = entry
    return call


def _search_details(entry, args, kwargs):
    entry.update(query=args[1], top_k=args[2],
                 eligible_ids=sorted(kwargs.get('eligible_ids', [])))


def _generation_details(entry, args, kwargs):
    entry.update(prompt=args[1], schema=kwargs.get('schema'))
    # This is the exact generator input, not a reconstructed/oracle pack.
    entry['packed_input'] = json.loads(args[1].split('\n', 1)[1])


def provider_preflight(llm):
    """Inspect existing durable state, without a probe, reset or fallback."""
    if (type(llm) is not client.GeminiClient or llm.model != 'gemini-3.5-flash-lite'
            or llm.max_retries != 0 or llm.project_router is not None
            or llm.quota_governor is None or llm.overload_circuit is None):
        raise ValueError('fixed_existing_native_provider_required')
    governor = llm.quota_governor
    result = dict(model=llm.model, timeout=llm.timeout, max_retries=llm.max_retries,
                  generation_config=llm.generation_config, quota_scope=governor.scope,
                  quota_policy=asdict(governor.policy), local_accounting=governor.snapshot(),
                  cooldown_seconds=llm.overload_circuit.remaining_seconds(),
                  entitlement_verified=False)
    if result['cooldown_seconds'] or result['local_accounting']['in_flight']:
        raise ValueError('existing_provider_cooldown_or_inflight')
    return result


@contextmanager
def observe_pipeline():
    """Wrap actual functions, return their exact values and propagate failures."""
    def scope_details(entry, args, kwargs):
        query, year, topic, clarify = uet_evidence.resolve_uet_question(
            args[0], kwargs.get('history'), selected_year=kwargs.get('selected_year'))
        entry.update(query=query, year=year, topic=topic, clarification=clarify)

    with ExitStack() as stack:
        targets = [
            (BM25Index, 'search', 'bm25', _search_details),
            (DenseIndex, 'search', 'dense', _search_details),
            (uet, 'reciprocal_rank_fusion', 'fusion', None),
            (uet_answer, 'collect_uet_evidence', 'routing_and_retrieval', scope_details),
            (client.GeminiClient, 'generate_json', 'generation', _generation_details),
            (client, '_request_json', 'provider_transport', None),
            (uet_answer, '_validate_claims', 'validation', None),
            (uet_grounded, 'validate_grounded_response', 'validation', None),
        ]
        for obj, attribute, name, details in targets:
            stack.enter_context(patch.object(obj, attribute,
                _observed(name, getattr(obj, attribute), details)))
        yield
