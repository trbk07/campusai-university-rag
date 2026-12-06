"""Single-host, durable admission for Gemini text requests.

Counters contain no credentials or prompts. Reservations are charged even on
failure/crash; releasing an in-flight lease never refunds the attempt. Token
reservations are estimates, reconciled upwards from returned provider usage.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import sqlite3
import time
from zoneinfo import ZoneInfo

from .quota_store import QuotaStore, SQLiteQuotaStore


class QuotaExceeded(Exception):
    def __init__(self, reason, seconds=None):
        self.reason = reason
        self.retry_after_seconds = None if seconds is None else max(1, math.ceil(seconds))
        super().__init__('provider request exceeds local admission budget')


class QuotaStateError(Exception):
    """A stale worker cannot use a different policy for the same scope."""


@dataclass(frozen=True)
class QuotaPolicy:
    requests_per_minute: int
    input_tokens_per_minute: int | None = None
    requests_per_day: int | None = None
    total_tokens_per_day: int | None = None
    max_in_flight: int = 1

    def __post_init__(self):
        for name, value in asdict(self).items():
            if value is None and name not in {'requests_per_minute', 'max_in_flight'}:
                continue
            minimum = 0 if name == 'requests_per_minute' else 1
            if type(value) is not int or not minimum <= value <= 1_000_000_000:
                raise ValueError(f'quota {name} must be an integer >= {minimum}')


def estimate_gemini_tokens(body):
    """Conservative text-only estimate, NOT a guaranteed tokenizer bound.

    Count all serialized UTF-8 payload bytes plus framing headroom. This avoids
    a second paid/network token-count request. Keep the output ceiling reserved
    even when an answer is short. Unknown multimodal/cached input fails closed.
    """
    def unsupported(value):
        if isinstance(value, dict):
            return bool({'fileData', 'inlineData', 'cachedContent'} & value.keys()) or any(
                unsupported(item) for item in value.values())
        return isinstance(value, list) and any(unsupported(item) for item in value)

    if unsupported(body):
        raise ValueError('quota admission supports uncached text input only')
    config = body.get('generationConfig', {})
    output = config.get('maxOutputTokens')
    candidates = config.get('candidateCount', 1)
    if type(output) is not int or output < 1 or type(candidates) is not int or candidates < 1:
        raise ValueError('quota admission requires a positive maxOutputTokens and candidateCount')
    return len(json.dumps(body, ensure_ascii=False).encode('utf-8')) + 1024, output * candidates


class QuotaGovernor:
    """Atomic check-and-reserve across threads/processes using SQLite or RemoteKV.

    One scope must cover every app credential/worker sharing a provider quota.
    Other apps and other machines are outside these counters. Reconfiguring a
    policy preserves usage and causes stale workers to fail closed.
    """
    def __init__(self, path, scope, policy, *, max_wait_seconds=2, store: QuotaStore | None = None):
        if not isinstance(scope, str) or not scope.strip() or len(scope) > 200:
            raise ValueError('quota scope must be a nonempty logical project/model identity')
        if store is None:
            if not isinstance(path, (str, Path)) or not str(path).strip() or str(path) == ':memory:':
                raise ValueError('quota state_path must be a durable file path')
            self.path = Path(path)
            self.store: QuotaStore = SQLiteQuotaStore(provider_path=self.path)
        else:
            self.path = Path(path) if path is not None else None
            self.store = store
        if (isinstance(max_wait_seconds, bool) or not isinstance(max_wait_seconds, (int, float))
                or not math.isfinite(max_wait_seconds) or not 0 <= max_wait_seconds <= 20):
            raise ValueError('quota max_wait_seconds must be between 0 and 20')
        self.scope, self.policy = scope, policy
        self.max_wait_seconds = max_wait_seconds
        self.timezone = ZoneInfo('America/Los_Angeles')
        self.identity = json.dumps(asdict(policy), sort_keys=True)
        self.store.init_provider_quota(scope, self.identity)

    @contextmanager
    def transaction(self):
        if self.path is None:
            raise ValueError('quota transaction() is only available for SQLiteQuotaStore')
        db = sqlite3.connect(self.path, timeout=1)
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        finally:
            db.close()

    def _day(self, now):
        local = datetime.fromtimestamp(now, self.timezone)
        tomorrow = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return local.date().isoformat(), tomorrow.timestamp() - now

    def _reserve_once(self, input_tokens, output_tokens, lease_seconds):
        p = self.policy
        total = input_tokens + output_tokens
        if ((p.input_tokens_per_minute is not None and input_tokens > p.input_tokens_per_minute)
                or (p.total_tokens_per_day is not None and total > p.total_tokens_per_day)):
            raise QuotaExceeded('request_too_large')
        now = time.time()
        day, reset_after = self._day(now)
        policy_dict = {
            **asdict(p),
            '_day_fn': self._day,
        }
        return self.store.reserve_provider_quota(
            self.scope,
            self.identity,
            policy_dict,
            input_tokens,
            total,
            lease_seconds,
            now,
            day,
            reset_after,
        )

    def reserve(self, input_tokens, output_tokens, *, lease_seconds, check=None):
        for value in (input_tokens, output_tokens, lease_seconds):
            if type(value) is not int or value < 0:
                raise ValueError('quota reservation values must be nonnegative integers')
        if not lease_seconds:
            raise ValueError('quota lease_seconds must be positive')
        deadline = time.monotonic() + self.max_wait_seconds
        while True:
            if check is not None:
                check()
            reservation, delay, reason = self._reserve_once(input_tokens, output_tokens, lease_seconds)
            if reservation is not None:
                return reservation
            remaining = deadline - time.monotonic()
            # A lease is a crash-recovery deadline, not the expected completion
            # time. The running request can release it on the next poll. Do not
            # reject a queued question just because its neighbour has a 65s lease.
            if remaining <= 0 or (reason != 'in_flight' and delay > remaining):
                raise QuotaExceeded(reason, delay)
            # No SQLite lock is held while waiting. Recheck outage/policy/state.
            sleep_cap = 0.25 if reason == 'in_flight' else 1.0
            time.sleep(min(delay, remaining, sleep_cap))

    def finish(self, reservation, usage=None):
        usage = usage if isinstance(usage, dict) else {}
        def count(name):
            value = usage.get(name)
            return value if type(value) is int and 0 <= value <= 1_000_000_000 else None
        actual_input, actual_total = count('promptTokenCount'), count('totalTokenCount')
        day, _ = self._day(time.time())
        self.store.finish_provider_quota(self.scope, reservation, actual_input, actual_total, day)

    def observe(self, observations):
        """Persist safe provider-reported limits; do not silently change policy."""
        allowed = {'requests_per_minute', 'requests_per_day', 'input_tokens_per_minute'}
        validated = []
        for item in observations:
            kind, value = item['kind'], item['value']
            if kind not in allowed or (value is not None and
                    (type(value) is not int or not 0 <= value <= 1_000_000_000)):
                raise ValueError('invalid provider quota observation')
            validated.append({'kind': kind, 'value': value})
        self.store.observe_provider_quota(self.scope, validated, time.time())

    def snapshot(self):
        """Internal accounting, never a provider quota/entitlement lookup."""
        data = self.store.snapshot_provider_quota(self.scope, time.time(), self._day)
        data['day_timezone'] = str(self.timezone)
        return data
