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
import secrets
import sqlite3
import time


class AdmissionDenied(Exception):
    def __init__(self, reason, retry_after):
        self.reason = reason
        self.retry_after = max(1, math.ceil(retry_after))
        super().__init__(reason)


class DurableQueryAdmission:
    def __init__(self, state, *, daily_limit, global_rpm=10, client_rpm=5):
        if (type(daily_limit) is not int or not 1 <= daily_limit <= 10000
                or type(global_rpm) is not int or not 1 <= global_rpm <= 15
                or type(client_rpm) is not int or not 1 <= client_rpm <= min(5, global_rpm)):
            raise ValueError('invalid_public_query_limits')
        state = Path(state)
        state.mkdir(parents=True, exist_ok=True)
        key_path = state / 'uet-client-identity.key'
        # Never silently rotate a missing key next to existing counters.
        self.path = state / 'uet-query-admission.sqlite3'
        if not key_path.exists() and self.path.exists():
            raise ValueError('public_admission_identity_key_missing')
        try:
            with key_path.open('xb') as stream:
                stream.write(secrets.token_bytes(32))
            key_path.chmod(0o600)
        except FileExistsError:
            pass
        self.key = key_path.read_bytes()
        if len(self.key) != 32:
            raise ValueError('public_admission_identity_key_invalid')
        self.policy = (daily_limit, global_rpm, client_rpm)
        with self.transaction() as db:
            db.execute('CREATE TABLE IF NOT EXISTS policy '
                       '(id INTEGER PRIMARY KEY CHECK(id=1), daily INTEGER, global_rpm INTEGER, '
                       'client_rpm INTEGER, last_seen REAL)')
            db.execute('CREATE TABLE IF NOT EXISTS requests (started REAL, day TEXT, client TEXT)')
            db.execute('CREATE INDEX IF NOT EXISTS request_time ON requests(started)')
            db.execute('INSERT INTO policy VALUES (1,?,?,?,0) ON CONFLICT(id) DO UPDATE SET '
                       'daily=excluded.daily, global_rpm=excluded.global_rpm, client_rpm=excluded.client_rpm',
                       self.policy)

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=.5)
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        finally:
            db.close()

    def reserve(self, client):
        client = str(ip_address(client))
        denial = None
        with self.transaction() as db:
            daily, global_rpm, client_rpm, last_seen = db.execute(
                'SELECT daily,global_rpm,client_rpm,last_seen FROM policy WHERE id=1').fetchone()
            if (daily, global_rpm, client_rpm) != self.policy:
                raise ValueError('public_admission_policy_changed')
            now = max(time.time(), last_seen)
            day = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
            # Keep a rolling minute intact across midnight; old rows are pruned.
            identity = hmac.new(self.key, client.encode(), sha256).hexdigest()
            rows = db.execute('SELECT started,day,client FROM requests ORDER BY started').fetchall()
            minute = [r for r in rows if r[0] > now - 60]
            own = [r for r in minute if r[2] == identity]
            delays = []
            if sum(r[1] == day for r in rows) >= daily:
                delays.append((86400 - now % 86400, 'daily_budget'))
            if len(minute) >= global_rpm:
                delays.append((minute[-global_rpm][0] + 60 - now, 'global_rate'))
            if len(own) >= client_rpm:
                delays.append((own[-client_rpm][0] + 60 - now, 'client_rate'))
            if delays:
                delay, reason = max(delays)
                denial = AdmissionDenied(reason, delay + max(0, now - time.time()))
            else:
                db.execute('INSERT INTO requests VALUES (?,?,?)', (now, day, identity))
            db.execute('UPDATE policy SET last_seen=? WHERE id=1', (now,))
            db.execute('DELETE FROM requests WHERE day<>? AND started<=?', (day, now - 60))
        if denial:
            raise denial
