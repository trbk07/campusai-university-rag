"""Single-host public query admission; stores counters, never prompts or raw IPs.

This is separate from provider quota accounting. Failed downstream requests are
charged. Keep the database and identity key on the same persistent state volume.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import hmac
from ipaddress import ip_address
import math
from pathlib import Path
import sqlite3
import time

from campusai.llm.quota_store import QuotaStore, SQLiteQuotaStore


class AdmissionDenied(Exception):
    def __init__(self, reason, retry_after):
        self.reason = reason
        self.retry_after = max(1, math.ceil(retry_after))
        super().__init__(reason)


class DurableQueryAdmission:
    def __init__(self, state, *, daily_limit, global_rpm=15, client_rpm=12, store: QuotaStore | None = None):
        if (type(daily_limit) is not int or not 1 <= daily_limit <= 10000
                or type(global_rpm) is not int or not 1 <= global_rpm <= 15
                or type(client_rpm) is not int or not 1 <= client_rpm <= min(15, global_rpm)):
            raise ValueError('invalid_public_query_limits')
        if store is None:
            state = Path(state)
            self.path: Path | None = state / 'uet-query-admission.sqlite3'
            self.store: QuotaStore = SQLiteQuotaStore(admission_root=state)
        else:
            self.store = store
            self.path = Path(state) / 'uet-query-admission.sqlite3' if state is not None else None
        self.policy = (daily_limit, global_rpm, client_rpm)
        self.key = self.store.init_admission(daily_limit, global_rpm, client_rpm)

    @contextmanager
    def transaction(self):
        if self.path is None:
            raise ValueError('admission transaction() is only available for SQLiteQuotaStore')
        db = sqlite3.connect(self.path, timeout=.5)
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        finally:
            db.close()

    def reserve(self, client):
        client = str(ip_address(client))
        now = time.time()
        day = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
        identity = hmac.new(self.key, client.encode(), sha256).hexdigest()
        admitted, reason, retry_after = self.store.reserve_admission(identity, self.policy, now, day)
        if not admitted:
            raise AdmissionDenied(reason, retry_after)
