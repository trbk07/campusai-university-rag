"""Harness-only observation of unchanged UET inference; never a public API."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar, copy_context
from copy import deepcopy
from dataclasses import asdict
import json
from threading import Lock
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


class _ObservedExecutor(ThreadPoolExecutor):
    def submit(self, fn, /, *args, **kwargs):
        observation = _active.get()
        if observation is None:
            return super().submit(fn, *args, **kwargs)
        future = super().submit(copy_context().run, fn, *args, **kwargs)
        observation['workers'].append(future)
        return future


@contextmanager
def observed_request():
    trace = {'retriever_calls': [], 'provider_attempts': []}
    observation = {'trace': trace, 'workers': [], 'lock': Lock(), 'closed': False}
    token = _active.set(observation)
    try:
        with capture_request() as timings:
            trace['timings'] = timings
            yield trace
    finally:
        with observation['lock']:
            observation['closed'] = True
            trace['unfinished_worker_tasks'] = sum(not worker.done() for worker in observation['workers'])
        trace['provider_accounting_complete'] = trace['unfinished_worker_tasks'] == 0
        trace['total_questions'] = 1
        trace['total_provider_calls'] = len(trace['provider_attempts'])
        reported = [entry['result'] for entry in trace['provider_attempts']
                    if isinstance(entry.get('result'), dict)]
        metadata = [result['usageMetadata'] for result in reported
                    if isinstance(result.get('usageMetadata'), dict)]
        usage = {}
        for key in ('promptTokenCount', 'candidatesTokenCount', 'totalTokenCount'):
            counts = [result.get(key) for result in metadata]
            measured = [value for value in counts if type(value) is int and value >= 0]
            usage[key] = {'reported_tokens': sum(measured), 'attempts_with_value': len(measured),
                          'attempts_without_value': trace['total_provider_calls'] - len(measured)}
        trace['provider_token_usage'] = usage
        versions = Counter(r['modelVersion'].strip() for r in reported
                           if isinstance(r.get('modelVersion'), str) and r['modelVersion'].strip())
        trace['provider_reported_models'] = {
            'attempts_by_model_version': dict(sorted(versions.items())),
            'attempts_without_model_version': trace['total_provider_calls'] - sum(versions.values()),
        }
        _active.reset(token)


def _observed(name, function, details=None):
    def call(*args, **kwargs):
        observation = _active.get()
        if observation is None:
            return function(*args, **kwargs)
        entry = {'stage': name}
        if details:
            details(entry, args, kwargs)
        observed_stage = entry['stage']
        started = time.monotonic_ns()
        entry['started_monotonic_ns'] = started
        try:
            result = function(*args, **kwargs)
            entry['result'] = deepcopy(result)
            return result
        except BaseException as error:
            # Exception strings/requests can contain credentials. Never record them.
            entry['error_type'] = type(error).__name__
            raise
        finally:
            completed = time.monotonic_ns()
            entry['completed_monotonic_ns'] = completed
            entry['elapsed_seconds'] = (completed - started) / 1e9
            with observation['lock']:
                if not observation['closed']:
                    _record(observation['trace'], observed_stage, entry)
    return call


def _record(trace, name, entry):
    if name in {'bm25', 'dense', 'fusion'}:
        trace['retriever_calls'].append(entry)
    elif name == 'provider_transport':
        trace['provider_attempts'].append(entry)
    else:
        if name in {'routing_and_retrieval', 'generation', 'semantic_planning', 'validation'}:
            trace.setdefault(name + '_attempts', []).append(entry)
        trace[name] = entry


def _search_details(entry, args, kwargs):
    entry.update(query=args[1], top_k=args[2],
                 eligible_ids=sorted(kwargs.get('eligible_ids', [])))


def _generation_details(entry, args, kwargs):
    prompt = args[1] if len(args) > 1 else kwargs['prompt']
    schema = args[2] if len(args) > 2 else kwargs.get('schema')
    entry.update(prompt=prompt, schema=schema)
    # Each UET caller appends its actual JSON input to its instruction text.
    # The semantic planner uses multiple instruction lines.
    try:
        payload = json.loads(prompt.rsplit('\n', 1)[-1])
    except (ValueError, TypeError):
        return
    if not isinstance(payload, dict):
        return
    if 'current_message' in payload and 'recent_dialogue' in payload:
        entry['stage'] = 'semantic_planning'
        entry['planning_input'] = payload
    else:
        entry['packed_input'] = payload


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
        stack.enter_context(patch.object(uet_answer, 'ThreadPoolExecutor', _ObservedExecutor))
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
