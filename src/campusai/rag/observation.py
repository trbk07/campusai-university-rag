"""Opt-in, request-local RAG observations; never enabled by HTTP inputs."""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from time import perf_counter_ns

_observer = ContextVar('campusai_rag_observer', default=None)


@contextmanager
def observe(callback):
    token = _observer.set(callback)
    try:
        yield
    finally:
        _observer.reset(token)


def emit(event, **payload):
    callback = _observer.get()
    if callback is not None:
        try:
            callback(deepcopy(dict(event=event, monotonic_ns=perf_counter_ns(), **payload)))
        except Exception:
            pass  # Diagnostics cannot change ranking, source contents or answers.
