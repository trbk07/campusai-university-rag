"""Persist endpoint overload/rate-limit cooldowns across workers and restarts.

Only health metadata is stored. An expired cooldown admits one real request,
never an extra probe; other callers fail fast until that request completes.
"""
from contextlib import contextmanager
from pathlib import Path
import sqlite3
import time
import math

from .quota_store import QuotaStore, SQLiteQuotaStore


class ProviderCoolingDown(Exception):
    def __init__(self, seconds, error_code="provider_overloaded"):
        self.retry_after_seconds = max(1, int(seconds + 0.999))
        self.provider_error_code = error_code
        super().__init__("provider temporarily unavailable")


class OverloadCircuit:
    def __init__(self, path, endpoint, *, cooldown=60, maximum=300, store: QuotaStore | None = None):
        if store is None:
            self.path = Path(path)
            self.store: QuotaStore = SQLiteQuotaStore(circuit_path=self.path)
        else:
            self.path = Path(path) if path is not None else None
            self.store = store
        self.endpoint = endpoint
        self.cooldown, self.maximum = cooldown, maximum
        self.store.init_circuit(endpoint)

    @contextmanager
    def transaction(self):
        if self.path is None:
            raise ValueError("circuit transaction() is only available for SQLiteQuotaStore")
        db = sqlite3.connect(self.path, timeout=1)
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    def acquire(self, timeout):
        ok, generation, delay, code = self.store.acquire_circuit(self.endpoint, timeout, time.time())
        if not ok:
            raise ProviderCoolingDown(delay, code)
        return generation

    def failed(self, generation, *, overloaded, rate_limited=False, retry_after=None):
        if not isinstance(retry_after, (int, float)) or not math.isfinite(retry_after):
            retry_after = None
        self.store.failed_circuit(
            self.endpoint,
            generation,
            overloaded=overloaded,
            rate_limited=rate_limited,
            retry_after=retry_after,
            cooldown=self.cooldown,
            maximum=self.maximum,
            now_time=time.time(),
        )

    def check(self, generation):
        # Requests admitted while healthy may have waited in the rate limiter.
        # Recheck just before transport so a later 503 cancels queued work too.
        ok, delay, code = self.store.check_circuit(self.endpoint, generation, time.time())
        if not ok:
            raise ProviderCoolingDown(delay, code)

    def remaining_seconds(self):
        """Read cooldown without admitting a probe or calling the provider."""
        return self.cooldown_status()[0]

    def cooldown_status(self):
        """Return the remaining wait and its actual reason atomically."""
        until, probe_until, code = self.store.cooldown_status_circuit(self.endpoint)
        return max(0, int(max(until, probe_until) - time.time() + 0.999)), code

    def succeeded(self, generation):
        self.store.succeeded_circuit(self.endpoint, generation)

    def abandon(self, generation):
        """Release a recovery lease when local admission stopped before send."""
        self.store.abandon_circuit(self.endpoint, generation)
