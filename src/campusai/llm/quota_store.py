"""Durable quota and circuit-breaker storage backends (SQLite + Remote HTTP KV).

Only technical admission counters, provider quota leases/counts, and endpoint
circuit-breaker metadata are stored. Prompts, answers, chat history, user
accounts, and raw client IP addresses are never persisted.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import contextmanager
from ipaddress import ip_address
import json
import math
from pathlib import Path
import secrets
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from uuid import uuid4

DAILY_QUOTA_COUNTER_KEY = "daily_quota_counter"
CIRCUIT_BREAKER_STATE_KEY = "circuit_breaker_state"

_ADMISSION_INIT_LUA = """
local key = KEYS[1]
local policy_json = ARGV[1]
local expected_fp = ARGV[2]
local candidate_hex = ARGV[3]
local existing_policy = redis.call('HGET', key, 'admission:policy')
local existing_fp = redis.call('HGET', key, 'admission:hmac_fp')
local existing_hex = redis.call('HGET', key, 'admission:hmac_hex')
if expected_fp ~= '' then
  if existing_fp and existing_fp ~= expected_fp then
    return {'ERR', 'public_admission_identity_key_invalid'}
  end
  if not existing_fp then
    redis.call('HSET', key, 'admission:hmac_fp', expected_fp)
  end
else
  if existing_policy and not existing_hex then
    return {'ERR', 'public_admission_identity_key_missing'}
  end
  if not existing_hex then
    redis.call('HSET', key, 'admission:hmac_hex', candidate_hex)
    existing_hex = candidate_hex
  end
end
if not existing_policy then
  redis.call('HSET', key, 'admission:policy', policy_json)
  if not redis.call('HGET', key, 'admission:last_seen') then
    redis.call('HSET', key, 'admission:last_seen', '0')
  end
  if not redis.call('HGET', key, 'admission:day') then
    redis.call('HSET', key, 'admission:day', '')
  end
  if not redis.call('HGET', key, 'admission:daily_count') then
    redis.call('HSET', key, 'admission:daily_count', '0')
  end
  if not redis.call('HGET', key, 'admission:requests') then
    redis.call('HSET', key, 'admission:requests', '[]')
  end
else
  redis.call('HSET', key, 'admission:policy', policy_json)
end
return {'OK', existing_hex or ''}
"""

_ADMISSION_RESERVE_LUA = """
local key = KEYS[1]
local expected_policy = ARGV[1]
local identity = ARGV[2]
local req_now = tonumber(ARGV[3])
local req_day = ARGV[4]
local daily_limit = tonumber(ARGV[5])
local global_rpm = tonumber(ARGV[6])
local client_rpm = tonumber(ARGV[7])

local stored_policy = redis.call('HGET', key, 'admission:policy')
if not stored_policy then
  return {'ERR', 'public_admission_uninitialized'}
end
if stored_policy ~= expected_policy then
  return {'ERR', 'public_admission_policy_changed'}
end

local last_seen = tonumber(redis.call('HGET', key, 'admission:last_seen') or '0')
local now = math.max(req_now, last_seen)
local stored_day = redis.call('HGET', key, 'admission:day') or ''
local daily_count = tonumber(redis.call('HGET', key, 'admission:daily_count') or '0')
if stored_day ~= req_day then
  stored_day = req_day
  daily_count = 0
end

local raw_reqs = redis.call('HGET', key, 'admission:requests') or '[]'
local reqs = cjson.decode(raw_reqs)
local minute = {}
local own = {}
local cutoff = now - 60.0
for _, row in ipairs(reqs) do
  local t = tonumber(row[1])
  local id = row[2]
  if t > cutoff then
    table.insert(minute, {t, id})
    if id == identity then
      table.insert(own, t)
    end
  end
end

local max_delay = 0.0
local reason = ''
if daily_count >= daily_limit then
  local d = 86400.0 - (now % 86400.0)
  if d > max_delay then
    max_delay = d
    reason = 'daily_budget'
  end
end
if #minute >= global_rpm then
  local idx = #minute - global_rpm + 1
  local d = minute[idx][1] + 60.0 - now
  if d > max_delay or (d == max_delay and reason < 'global_rate') then
    max_delay = d
    reason = 'global_rate'
  end
end
if #own >= client_rpm then
  local idx = #own - client_rpm + 1
  local d = own[idx] + 60.0 - now
  if d > max_delay or (d == max_delay and reason < 'client_rate') then
    max_delay = d
    reason = 'client_rate'
  end
end

redis.call('HSET', key, 'admission:last_seen', tostring(now))
redis.call('HSET', key, 'admission:day', stored_day)

if reason ~= '' then
  redis.call('HSET', key, 'admission:daily_count', tostring(daily_count))
  redis.call('HSET', key, 'admission:requests', cjson.encode(minute))
  local clock_adjust = math.max(0.0, now - req_now)
  return {'DENY', reason, tostring(max_delay + clock_adjust)}
end

daily_count = daily_count + 1
table.insert(minute, {now, identity})
redis.call('HSET', key, 'admission:daily_count', tostring(daily_count))
redis.call('HSET', key, 'admission:requests', cjson.encode(minute))
return {'OK', 'admitted', '0'}
"""

_PROVIDER_INIT_LUA = """
local key = KEYS[1]
local field = 'provider:' .. ARGV[1]
local policy_id = ARGV[2]
local raw = redis.call('HGET', key, field)
local state
if not raw then
  state = {
    policy = policy_id,
    last_seen = 0,
    next_start = 0,
    day = '',
    daily_attempts = 0,
    daily_tokens = 0,
    minute = {},
    leases = {},
    observations = {}
  }
else
  state = cjson.decode(raw)
  state.policy = policy_id
end
redis.call('HSET', key, field, cjson.encode(state))
return 'OK'
"""

_PROVIDER_RESERVE_LUA = """
local key = KEYS[1]
local field = 'provider:' .. ARGV[1]
local policy_id = ARGV[2]
local rpm = tonumber(ARGV[3])
local input_tpm = ARGV[4] ~= '' and tonumber(ARGV[4]) or nil
local rpd = ARGV[5] ~= '' and tonumber(ARGV[5]) or nil
local total_tpd = ARGV[6] ~= '' and tonumber(ARGV[6]) or nil
local max_in_flight = tonumber(ARGV[7])
local input_tokens = tonumber(ARGV[8])
local total_tokens = tonumber(ARGV[9])
local lease_seconds = tonumber(ARGV[10])
local req_now = tonumber(ARGV[11])
local req_day = ARGV[12]
local reset_after = tonumber(ARGV[13])
local reservation_id = ARGV[14]

local raw = redis.call('HGET', key, field)
if not raw then
  return {'ERR', 'quota_uninitialized'}
end
local state = cjson.decode(raw)
if state.policy ~= policy_id then
  return {'ERR', 'policy_changed'}
end

local now = math.max(req_now, tonumber(state.last_seen or 0))
if (state.day or '') ~= req_day then
  state.day = req_day
  state.daily_attempts = 0
  state.daily_tokens = 0
end

local minute = {}
local cutoff = now - 60.0
for _, row in ipairs(state.minute or {}) do
  if tonumber(row[2]) > cutoff then
    table.insert(minute, row)
  end
end

local active_leases = {}
local lease_times = {}
for rid, l_until in pairs(state.leases or {}) do
  local u = tonumber(l_until)
  if u > now then
    active_leases[rid] = u
    table.insert(lease_times, u)
  end
end
table.sort(lease_times)

local max_delay = math.max(0.0, tonumber(state.next_start or 0) - now)
local reason = 'rpm_spacing'

if rpm > 0 and #minute >= rpm then
  local idx = #minute - rpm + 1
  local d = tonumber(minute[idx][2]) + 60.0 - now
  if d > max_delay or (d == max_delay and 'rpm' > reason) then
    max_delay = d
    reason = 'rpm'
  end
end

if input_tpm ~= nil then
  local used = 0
  for _, row in ipairs(minute) do
    used = used + tonumber(row[3])
  end
  for _, row in ipairs(minute) do
    if used + input_tokens <= input_tpm then
      break
    end
    used = used - tonumber(row[3])
    local d = tonumber(row[2]) + 60.0 - now
    if d > max_delay or (d == max_delay and 'input_tpm' > reason) then
      max_delay = d
      reason = 'input_tpm'
    end
  end
end

if rpd ~= nil and tonumber(state.daily_attempts or 0) >= rpd then
  if reset_after > max_delay or (reset_after == max_delay and 'rpd' > reason) then
    max_delay = reset_after
    reason = 'rpd'
  end
end

if total_tpd ~= nil and tonumber(state.daily_tokens or 0) + total_tokens > total_tpd then
  if reset_after > max_delay or (reset_after == max_delay and 'total_tpd' > reason) then
    max_delay = reset_after
    reason = 'total_tpd'
  end
end

if #lease_times >= max_in_flight then
  local idx = #lease_times - max_in_flight + 1
  local d = lease_times[idx] - now
  if d > max_delay or (d == max_delay and 'in_flight' > reason) then
    max_delay = d
    reason = 'in_flight'
  end
end

state.minute = minute
state.leases = active_leases

if max_delay > 0.0 then
  redis.call('HSET', key, field, cjson.encode(state))
  local clock_adjust = math.max(0.0, now - req_now)
  return {'WAIT', tostring(max_delay + clock_adjust), reason}
end

state.daily_attempts = tonumber(state.daily_attempts or 0) + 1
state.daily_tokens = tonumber(state.daily_tokens or 0) + total_tokens
table.insert(state.minute, {reservation_id, now, input_tokens, total_tokens})
state.leases[reservation_id] = now + lease_seconds
state.last_seen = now
local interval = rpm > 0 and (60.0 / rpm) or 0.0
state.next_start = now + interval
redis.call('HSET', key, field, cjson.encode(state))
return {'OK', reservation_id, '0'}
"""

_PROVIDER_FINISH_LUA = """
local key = KEYS[1]
local field = 'provider:' .. ARGV[1]
local reservation_id = ARGV[2]
local actual_input = ARGV[3] ~= '' and tonumber(ARGV[3]) or nil
local actual_total = ARGV[4] ~= '' and tonumber(ARGV[4]) or nil
local req_day = ARGV[5]

local raw = redis.call('HGET', key, field)
if not raw then
  return 'OK'
end
local state = cjson.decode(raw)
if state.leases then
  state.leases[reservation_id] = nil
end
local old_total = nil
for _, row in ipairs(state.minute or {}) do
  if row[1] == reservation_id then
    local old_in = tonumber(row[3])
    old_total = tonumber(row[4])
    local new_in = math.max(old_in, actual_input or 0)
    local new_total = math.max(old_total, actual_total or 0, actual_input or 0)
    row[3] = new_in
    row[4] = new_total
    if (state.day or '') == req_day and new_total > old_total then
      state.daily_tokens = tonumber(state.daily_tokens or 0) + (new_total - old_total)
    end
    break
  end
end
redis.call('HSET', key, field, cjson.encode(state))
return 'OK'
"""

_PROVIDER_OBSERVE_LUA = """
local key = KEYS[1]
local field = 'provider:' .. ARGV[1]
local obs_json = ARGV[2]
local observed_at = tonumber(ARGV[3])
local raw = redis.call('HGET', key, field)
if not raw then
  return {'ERR', 'quota_uninitialized'}
end
local state = cjson.decode(raw)
state.observations = state.observations or {}
local items = cjson.decode(obs_json)
for _, item in ipairs(items) do
  state.observations[item[1]] = {value = item[2], observed_at = observed_at}
end
redis.call('HSET', key, field, cjson.encode(state))
return 'OK'
"""

_PROVIDER_SNAPSHOT_LUA = """
local key = KEYS[1]
local field = 'provider:' .. ARGV[1]
local raw = redis.call('HGET', key, field)
if not raw then
  return {'ERR', 'quota_uninitialized'}
end
return raw
"""

_CIRCUIT_INIT_LUA = """
local key = KEYS[2]
local field = 'circuit:' .. ARGV[1]
if not redis.call('HGET', key, field) then
  redis.call('HSET', key, field, cjson.encode({
    failures = 0,
    until_ts = 0,
    probe_until = 0,
    generation = 0,
    error_code = 'provider_overloaded'
  }))
end
return 'OK'
"""

_CIRCUIT_ACQUIRE_LUA = """
local key = KEYS[2]
local field = 'circuit:' .. ARGV[1]
local timeout = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local raw = redis.call('HGET', key, field)
if not raw then
  return {'ERR', 'circuit_uninitialized'}
end
local state = cjson.decode(raw)
local until_ts = tonumber(state.until_ts or 0)
local probe_until = tonumber(state.probe_until or 0)
local limit = math.max(until_ts, probe_until)
if limit > now then
  return {'COOL', tostring(limit - now), state.error_code or 'provider_overloaded'}
end
if tonumber(state.failures or 0) > 0 then
  state.probe_until = now + timeout + 5.0
  state.generation = tonumber(state.generation or 0) + 1
  redis.call('HSET', key, field, cjson.encode(state))
end
return {'OK', tostring(state.generation or 0), ''}
"""

_CIRCUIT_CHECK_LUA = """
local key = KEYS[2]
local field = 'circuit:' .. ARGV[1]
local expected_gen = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local raw = redis.call('HGET', key, field)
if not raw then
  return {'ERR', 'circuit_uninitialized'}
end
local state = cjson.decode(raw)
local until_ts = tonumber(state.until_ts or 0)
local probe_until = tonumber(state.probe_until or 0)
local current_gen = tonumber(state.generation or 0)
if current_gen ~= expected_gen or until_ts > now then
  return {'COOL', tostring(math.max(until_ts, probe_until) - now), state.error_code or 'provider_overloaded'}
end
return {'OK', '0', ''}
"""

_CIRCUIT_FAILED_LUA = """
local key = KEYS[2]
local field = 'circuit:' .. ARGV[1]
local expected_gen = tonumber(ARGV[2])
local overloaded = ARGV[3] == '1'
local rate_limited = ARGV[4] == '1'
local retry_after = ARGV[5] ~= '' and tonumber(ARGV[5]) or 0.0
local cooldown = tonumber(ARGV[6])
local maximum = tonumber(ARGV[7])
local now = tonumber(ARGV[8])
local raw = redis.call('HGET', key, field)
if not raw then
  return {'ERR', 'circuit_uninitialized'}
end
local state = cjson.decode(raw)
if overloaded or rate_limited then
  local failures = tonumber(state.failures or 0) + 1
  local exp = math.min(failures - 1, 20)
  local delay = math.min(maximum, cooldown * (2 ^ exp))
  delay = math.max(delay, retry_after)
  state.failures = failures
  state.until_ts = math.max(tonumber(state.until_ts or 0), now + delay)
  state.probe_until = 0
  state.generation = tonumber(state.generation or 0) + 1
  state.error_code = rate_limited and 'provider_rate_limited' or 'provider_overloaded'
elseif tonumber(state.generation or 0) == expected_gen and tonumber(state.failures or 0) > 0 then
  state.until_ts = now + cooldown
  state.probe_until = 0
end
redis.call('HSET', key, field, cjson.encode(state))
return 'OK'
"""

_CIRCUIT_SUCCEEDED_LUA = """
local key = KEYS[2]
local field = 'circuit:' .. ARGV[1]
local expected_gen = tonumber(ARGV[2])
local raw = redis.call('HGET', key, field)
if not raw then
  return 'OK'
end
local state = cjson.decode(raw)
if tonumber(state.generation or 0) == expected_gen then
  state.failures = 0
  state.until_ts = 0
  state.probe_until = 0
  redis.call('HSET', key, field, cjson.encode(state))
end
return 'OK'
"""

_CIRCUIT_ABANDON_LUA = """
local key = KEYS[2]
local field = 'circuit:' .. ARGV[1]
local expected_gen = tonumber(ARGV[2])
local raw = redis.call('HGET', key, field)
if not raw then
  return 'OK'
end
local state = cjson.decode(raw)
if tonumber(state.generation or 0) == expected_gen then
  state.probe_until = 0
  redis.call('HSET', key, field, cjson.encode(state))
end
return 'OK'
"""

_CIRCUIT_STATUS_LUA = """
local key = KEYS[2]
local field = 'circuit:' .. ARGV[1]
local raw = redis.call('HGET', key, field)
if not raw then
  return {'ERR', 'circuit_uninitialized'}
end
local state = cjson.decode(raw)
return {tostring(state.until_ts or 0), tostring(state.probe_until or 0), state.error_code or 'provider_overloaded'}
"""


class QuotaStoreUnavailable(RuntimeError):
    """Fail-closed error raised when durable quota/circuit state cannot be verified."""


class QuotaStore(ABC):
    """Minimal atomic storage interface for local SQLite or remote KV quota/circuit state."""

    @property
    @abstractmethod
    def store_id(self) -> str:
        """Stable identifier for cache/governor scoping."""

    @abstractmethod
    def init_admission(self, daily_limit: int, global_rpm: int, client_rpm: int) -> bytes:
        """Initialize admission policy and return the 32-byte client HMAC key."""

    @abstractmethod
    def reserve_admission(self, identity: str, policy: tuple[int, int, int],
                          now_time: float, day_str: str) -> tuple[bool, str | None, float]:
        """Atomically check and increment admission counters."""

    @abstractmethod
    def init_provider_quota(self, scope: str, policy_identity: str) -> None:
        """Register or update provider policy metadata for scope."""

    @abstractmethod
    def reserve_provider_quota(self, scope: str, policy_identity: str, policy: dict,
                               input_tokens: int, total_tokens: int, lease_seconds: int,
                               now_time: float, day_str: str,
                               reset_after: float) -> tuple[str | None, float, str | None]:
        """Atomically check and reserve a provider attempt."""

    @abstractmethod
    def finish_provider_quota(self, scope: str, reservation: str,
                              actual_input: int | None, actual_total: int | None,
                              day_str: str) -> None:
        """Release in-flight lease and reconcile upward actual token counts."""

    @abstractmethod
    def observe_provider_quota(self, scope: str, observations: list[dict], observed_at: float) -> None:
        """Record provider-reported quota observations."""

    @abstractmethod
    def snapshot_provider_quota(self, scope: str, now_time: float, day_fn) -> dict:
        """Return internal accounting summary for scope."""

    @abstractmethod
    def init_circuit(self, endpoint: str) -> None:
        """Ensure circuit state exists for endpoint."""

    @abstractmethod
    def acquire_circuit(self, endpoint: str, timeout: float, now_time: float) -> tuple[bool, int, float, str]:
        """Acquire a request/probe generation or return remaining cooldown."""

    @abstractmethod
    def check_circuit(self, endpoint: str, generation: int, now_time: float) -> tuple[bool, float, str]:
        """Re-check circuit generation/cooldown before transport."""

    @abstractmethod
    def failed_circuit(self, endpoint: str, generation: int, *, overloaded: bool,
                       rate_limited: bool, retry_after: float | None,
                       cooldown: float, maximum: float, now_time: float) -> None:
        """Record provider overload/rate-limit or failed probe."""

    @abstractmethod
    def succeeded_circuit(self, endpoint: str, generation: int) -> None:
        """Reset circuit failure state when generation matches."""

    @abstractmethod
    def abandon_circuit(self, endpoint: str, generation: int) -> None:
        """Release recovery probe lease when admission aborted before transport."""

    @abstractmethod
    def cooldown_status_circuit(self, endpoint: str) -> tuple[float, float, str]:
        """Return raw (until, probe_until, error_code) for endpoint."""


class SQLiteQuotaStore(QuotaStore):
    """Persistent single-host SQLite backend for local dev, CI, and stateful VMs."""

    def __init__(self, *, admission_root: Path | str | None = None,
                 provider_path: Path | str | None = None,
                 circuit_path: Path | str | None = None) -> None:
        self.admission_root = Path(admission_root) if admission_root is not None else None
        self.admission_path = (self.admission_root / "uet-query-admission.sqlite3"
                               if self.admission_root is not None else None)
        self.provider_path = Path(provider_path) if provider_path is not None else None
        self.circuit_path = Path(circuit_path) if circuit_path is not None else None

    @property
    def store_id(self) -> str:
        target = self.provider_path or self.admission_path or self.circuit_path
        return f"sqlite:{target.resolve()}" if target is not None else "sqlite:uninitialized"

    @contextmanager
    def _tx(self, path: Path, timeout: float):
        effective_timeout = max(float(timeout), 5.0)
        db = sqlite3.connect(path, timeout=effective_timeout)
        try:
            db.execute(f"PRAGMA busy_timeout = {int(effective_timeout * 1000)}")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    def init_admission(self, daily_limit: int, global_rpm: int, client_rpm: int) -> bytes:
        if self.admission_root is None or self.admission_path is None:
            raise ValueError("SQLite admission store requires admission_root")
        self.admission_root.mkdir(parents=True, exist_ok=True)
        key_path = self.admission_root / "uet-client-identity.key"
        # Never silently rotate a missing key next to existing counters.
        if not key_path.exists() and self.admission_path.exists():
            raise ValueError("public_admission_identity_key_missing")
        try:
            with key_path.open("xb") as stream:
                stream.write(secrets.token_bytes(32))
            key_path.chmod(0o600)
        except FileExistsError:
            pass
        key = key_path.read_bytes()
        if len(key) != 32:
            raise ValueError("public_admission_identity_key_invalid")
        with self._tx(self.admission_path, 0.5) as db:
            db.execute("CREATE TABLE IF NOT EXISTS policy "
                       "(id INTEGER PRIMARY KEY CHECK(id=1), daily INTEGER, global_rpm INTEGER, "
                       "client_rpm INTEGER, last_seen REAL)")
            db.execute("CREATE TABLE IF NOT EXISTS requests (started REAL, day TEXT, client TEXT)")
            db.execute("CREATE INDEX IF NOT EXISTS request_time ON requests(started)")
            db.execute("INSERT INTO policy VALUES (1,?,?,?,0) ON CONFLICT(id) DO UPDATE SET "
                       "daily=excluded.daily, global_rpm=excluded.global_rpm, client_rpm=excluded.client_rpm",
                       (daily_limit, global_rpm, client_rpm))
        return key

    def reserve_admission(self, identity: str, policy: tuple[int, int, int],
                          now_time: float, day_str: str) -> tuple[bool, str | None, float]:
        if self.admission_path is None:
            raise ValueError("SQLite admission store requires admission_root")
        denial: tuple[str, float] | None = None
        with self._tx(self.admission_path, 0.5) as db:
            daily, global_rpm, client_rpm, last_seen = db.execute(
                "SELECT daily,global_rpm,client_rpm,last_seen FROM policy WHERE id=1").fetchone()
            if (daily, global_rpm, client_rpm) != policy:
                raise ValueError("public_admission_policy_changed")
            now = max(now_time, last_seen)
            from datetime import datetime, timezone
            day = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
            rows = db.execute("SELECT started,day,client FROM requests ORDER BY started").fetchall()
            minute = [r for r in rows if r[0] > now - 60]
            own = [r for r in minute if r[2] == identity]
            delays = []
            if sum(r[1] == day for r in rows) >= daily:
                delays.append((86400 - now % 86400, "daily_budget"))
            if len(minute) >= global_rpm:
                delays.append((minute[-global_rpm][0] + 60 - now, "global_rate"))
            if len(own) >= client_rpm:
                delays.append((own[-client_rpm][0] + 60 - now, "client_rate"))
            if delays:
                delay, reason = max(delays)
                denial = (reason, delay + max(0.0, now - now_time))
            else:
                db.execute("INSERT INTO requests VALUES (?,?,?)", (now, day, identity))
            db.execute("UPDATE policy SET last_seen=? WHERE id=1", (now,))
            db.execute("DELETE FROM requests WHERE day<>? AND started<=?", (day, now - 60))
        if denial is not None:
            return False, denial[0], denial[1]
        return True, None, 0.0

    def init_provider_quota(self, scope: str, policy_identity: str) -> None:
        if self.provider_path is None:
            raise ValueError("SQLite provider store requires provider_path")
        self.provider_path.parent.mkdir(parents=True, exist_ok=True)
        with self._tx(self.provider_path, 1.0) as db:
            db.execute("CREATE TABLE IF NOT EXISTS quota_state "
                       "(scope TEXT PRIMARY KEY, policy TEXT, last_seen REAL, next_start REAL)")
            db.execute("CREATE TABLE IF NOT EXISTS quota_attempts "
                       "(id TEXT PRIMARY KEY, scope TEXT, started REAL, day TEXT, input_tokens INTEGER, "
                       "total_tokens INTEGER, lease_until REAL, actual_input_tokens INTEGER, actual_total_tokens INTEGER)")
            db.execute("CREATE INDEX IF NOT EXISTS quota_scope_start ON quota_attempts (scope, started)")
            db.execute("CREATE TABLE IF NOT EXISTS quota_observations "
                       "(scope TEXT, kind TEXT, quota_value INTEGER, observed_at REAL, PRIMARY KEY(scope, kind))")
            db.execute("INSERT INTO quota_state VALUES (?, ?, 0, 0) "
                       "ON CONFLICT(scope) DO UPDATE SET policy=excluded.policy", (scope, policy_identity))

    def reserve_provider_quota(self, scope: str, policy_identity: str, policy: dict,
                               input_tokens: int, total_tokens: int, lease_seconds: int,
                               now_time: float, day_str: str,
                               reset_after: float) -> tuple[str | None, float, str | None]:
        del day_str, reset_after
        if self.provider_path is None:
            raise ValueError("SQLite provider store requires provider_path")
        from .quota import QuotaStateError
        with self._tx(self.provider_path, 1.0) as db:
            stored_policy, last_seen, next_start = db.execute(
                "SELECT policy, last_seen, next_start FROM quota_state WHERE scope=?", (scope,)).fetchone()
            if stored_policy != policy_identity:
                raise QuotaStateError("quota policy changed; restart stale worker")
            now = max(now_time, last_seen)
            day, reset = policy["_day_fn"](now)
            rows = db.execute("SELECT started, day, input_tokens, total_tokens, lease_until "
                              "FROM quota_attempts WHERE scope=? ORDER BY started", (scope,)).fetchall()
            minute = [row for row in rows if row[0] > now - 60]
            daily = [row for row in rows if row[1] == day]
            leases = sorted(row[4] for row in rows if row[4] > now)
            delays = [(max(0, next_start - now), "rpm_spacing")]
            rpm = policy["requests_per_minute"]
            itpm = policy["input_tokens_per_minute"]
            rpd = policy["requests_per_day"]
            ttd = policy["total_tokens_per_day"]
            max_flight = policy["max_in_flight"]
            if rpm and len(minute) >= rpm:
                delays.append((minute[len(minute) - rpm][0] + 60 - now, "rpm"))
            if itpm is not None:
                used = sum(row[2] for row in minute)
                for row in minute:
                    if used + input_tokens <= itpm:
                        break
                    used -= row[2]
                    delays.append((row[0] + 60 - now, "input_tpm"))
            if rpd is not None and len(daily) >= rpd:
                delays.append((reset, "rpd"))
            if ttd is not None and sum(row[3] for row in daily) + total_tokens > ttd:
                delays.append((reset, "total_tpd"))
            if len(leases) >= max_flight:
                delays.append((leases[len(leases) - max_flight] - now, "in_flight"))
            delay, reason = max(delays)
            if delay > 0:
                return None, delay + max(0, now - now_time), reason
            reservation = uuid4().hex
            db.execute("INSERT INTO quota_attempts VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL)",
                       (reservation, scope, now, day, input_tokens, total_tokens, now + lease_seconds))
            interval = 60 / rpm if rpm else 0
            db.execute("UPDATE quota_state SET last_seen=?, next_start=? WHERE scope=?",
                       (now, now + interval, scope))
            db.execute("DELETE FROM quota_attempts WHERE scope=? AND day<>? AND started<=? AND lease_until<=?",
                       (scope, day, now - 60, now))
            return reservation, 0.0, None

    def finish_provider_quota(self, scope: str, reservation: str,
                              actual_input: int | None, actual_total: int | None,
                              day_str: str) -> None:
        del day_str
        if self.provider_path is None:
            raise ValueError("SQLite provider store requires provider_path")
        with self._tx(self.provider_path, 1.0) as db:
            db.execute("UPDATE quota_attempts SET lease_until=0, input_tokens=MAX(input_tokens, ?), "
                       "total_tokens=MAX(total_tokens, ?, ?), actual_input_tokens=?, actual_total_tokens=? "
                       "WHERE id=? AND scope=?",
                       (actual_input or 0, actual_total or 0, actual_input or 0,
                        actual_input, actual_total, reservation, scope))

    def observe_provider_quota(self, scope: str, observations: list[dict], observed_at: float) -> None:
        if self.provider_path is None:
            raise ValueError("SQLite provider store requires provider_path")
        with self._tx(self.provider_path, 1.0) as db:
            for item in observations:
                db.execute("INSERT INTO quota_observations VALUES (?, ?, ?, ?) "
                           "ON CONFLICT(scope, kind) DO UPDATE SET quota_value=excluded.quota_value, "
                           "observed_at=excluded.observed_at",
                           (scope, item["kind"], item["value"], observed_at))

    def snapshot_provider_quota(self, scope: str, now_time: float, day_fn) -> dict:
        if self.provider_path is None:
            raise ValueError("SQLite provider store requires provider_path")
        with self._tx(self.provider_path, 1.0) as db:
            last_seen = db.execute("SELECT last_seen FROM quota_state WHERE scope=?", (scope,)).fetchone()[0]
            now = max(now_time, last_seen)
            day, _ = day_fn(now)
            rows = db.execute("SELECT started, day, input_tokens, total_tokens, lease_until "
                              "FROM quota_attempts WHERE scope=?", (scope,)).fetchall()
            observed = db.execute("SELECT kind, quota_value, observed_at FROM quota_observations "
                                  "WHERE scope=?", (scope,)).fetchall()
        result = {
            "day": day,
            "reserved_attempts_today": sum(row[1] == day for row in rows),
            "accounted_tokens_today": sum(row[3] for row in rows if row[1] == day),
            "reserved_attempts_last_minute": sum(row[0] > now - 60 for row in rows),
            "accounted_input_tokens_last_minute": sum(row[2] for row in rows if row[0] > now - 60),
            "in_flight": sum(row[4] > now for row in rows),
        }
        if observed:
            result["observed_provider_limits"] = {
                kind: {"value": value, "observed_at": stamp} for kind, value, stamp in observed
            }
        return result

    def init_circuit(self, endpoint: str) -> None:
        if self.circuit_path is None:
            raise ValueError("SQLite circuit store requires circuit_path")
        self.circuit_path.parent.mkdir(parents=True, exist_ok=True)
        with self._tx(self.circuit_path, 1.0) as db:
            db.execute("CREATE TABLE IF NOT EXISTS overload (endpoint TEXT PRIMARY KEY, "
                       "failures INTEGER, until REAL, probe_until REAL, generation INTEGER)")
            db.execute("CREATE TABLE IF NOT EXISTS provider_failure_reason "
                       "(endpoint TEXT PRIMARY KEY, error_code TEXT NOT NULL)")
            if "error_code" in {row[1] for row in db.execute("PRAGMA table_info(overload)")}:
                db.execute("INSERT OR IGNORE INTO provider_failure_reason SELECT endpoint, error_code FROM overload")
            db.execute("INSERT OR IGNORE INTO overload "
                       "(endpoint, failures, until, probe_until, generation) VALUES (?, 0, 0, 0, 0)", (endpoint,))
            db.execute("INSERT OR IGNORE INTO provider_failure_reason VALUES (?, 'provider_overloaded')", (endpoint,))

    def acquire_circuit(self, endpoint: str, timeout: float, now_time: float) -> tuple[bool, int, float, str]:
        if self.circuit_path is None:
            raise ValueError("SQLite circuit store requires circuit_path")
        with self._tx(self.circuit_path, 1.0) as db:
            failures, until, probe_until, generation, code = db.execute(
                "SELECT failures, until, probe_until, generation, error_code "
                "FROM overload JOIN provider_failure_reason USING(endpoint) WHERE endpoint=?",
                (endpoint,)).fetchone()
            if max(until, probe_until) > now_time:
                return False, generation, max(until, probe_until) - now_time, code
            if failures:
                db.execute("UPDATE overload SET probe_until=?, generation=generation+1 WHERE endpoint=?",
                           (now_time + timeout + 5, endpoint))
                generation += 1
            return True, generation, 0.0, code

    def check_circuit(self, endpoint: str, generation: int, now_time: float) -> tuple[bool, float, str]:
        if self.circuit_path is None:
            raise ValueError("SQLite circuit store requires circuit_path")
        with self._tx(self.circuit_path, 1.0) as db:
            until, probe_until, current, code = db.execute(
                "SELECT until, probe_until, generation, error_code "
                "FROM overload JOIN provider_failure_reason USING(endpoint) WHERE endpoint=?",
                (endpoint,)).fetchone()
            if current != generation or until > now_time:
                return False, max(until, probe_until) - now_time, code
            return True, 0.0, code

    def failed_circuit(self, endpoint: str, generation: int, *, overloaded: bool,
                       rate_limited: bool, retry_after: float | None,
                       cooldown: float, maximum: float, now_time: float) -> None:
        if self.circuit_path is None:
            raise ValueError("SQLite circuit store requires circuit_path")
        with self._tx(self.circuit_path, 1.0) as db:
            failures, current, until = db.execute(
                "SELECT failures, generation, until FROM overload WHERE endpoint=?", (endpoint,)).fetchone()
            if overloaded or rate_limited:
                failures += 1
                delay = min(maximum, cooldown * 2 ** min(failures - 1, 20))
                delay = max(delay, retry_after or 0)
                code = "provider_rate_limited" if rate_limited else "provider_overloaded"
                db.execute("UPDATE overload SET failures=?, until=?, probe_until=0, generation=generation+1 "
                           "WHERE endpoint=?", (failures, max(until, now_time + delay), endpoint))
                db.execute("UPDATE provider_failure_reason SET error_code=? WHERE endpoint=?", (code, endpoint))
            elif current == generation and failures:
                db.execute("UPDATE overload SET until=?, probe_until=0 WHERE endpoint=?",
                           (now_time + cooldown, endpoint))

    def succeeded_circuit(self, endpoint: str, generation: int) -> None:
        if self.circuit_path is None:
            raise ValueError("SQLite circuit store requires circuit_path")
        with self._tx(self.circuit_path, 1.0) as db:
            db.execute("UPDATE overload SET failures=0, until=0, probe_until=0 "
                       "WHERE endpoint=? AND generation=?", (endpoint, generation))

    def abandon_circuit(self, endpoint: str, generation: int) -> None:
        if self.circuit_path is None:
            raise ValueError("SQLite circuit store requires circuit_path")
        with self._tx(self.circuit_path, 1.0) as db:
            db.execute("UPDATE overload SET probe_until=0 WHERE endpoint=? AND generation=?",
                       (endpoint, generation))

    def cooldown_status_circuit(self, endpoint: str) -> tuple[float, float, str]:
        if self.circuit_path is None:
            raise ValueError("SQLite circuit store requires circuit_path")
        with self._tx(self.circuit_path, 1.0) as db:
            until, probe_until, code = db.execute(
                "SELECT until, probe_until, error_code "
                "FROM overload JOIN provider_failure_reason USING(endpoint) WHERE endpoint=?",
                (endpoint,)).fetchone()
        return until, probe_until, code


def _validate_remote_url(url: str, *, allow_insecure_loopback: bool) -> str:
    if not isinstance(url, str) or not url.strip():
        raise QuotaStoreUnavailable("QUOTA_STORE_URL must be a nonempty URL")
    cleaned = url.strip().rstrip("/")
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.hostname:
        raise QuotaStoreUnavailable("QUOTA_STORE_URL contains unsupported credentials or query components")
    if parsed.scheme == "https":
        return cleaned
    if parsed.scheme == "http" and allow_insecure_loopback:
        host = parsed.hostname.lower()
        if host == "localhost":
            return cleaned
        try:
            if ip_address(host).is_loopback:
                return cleaned
        except ValueError:
            pass
    raise QuotaStoreUnavailable("QUOTA_STORE_URL must use https")


class RemoteKVQuotaStore(QuotaStore):
    """Atomic HTTP/REST KV store (Upstash-compatible EVAL) for ephemeral free hosts.

    Stores ONLY two Redis keys: ``daily_quota_counter`` and ``circuit_breaker_state``.
    Fails closed (``QuotaStoreUnavailable``) whenever state cannot be verified.
    """

    def __init__(self, url: str, token: str, *, timeout_seconds: float = 3.0,
                 allow_insecure_loopback: bool = False,
                 client_hmac_key: bytes | None = None) -> None:
        self.url = _validate_remote_url(url, allow_insecure_loopback=allow_insecure_loopback)
        if (not isinstance(token, str) or not token.strip()
                or any(ch in token for ch in ("\r", "\n"))):
            raise QuotaStoreUnavailable("QUOTA_STORE_TOKEN must be a valid nonempty token")
        self._token = token.strip()
        if (isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float))
                or not math.isfinite(timeout_seconds) or not 0.1 <= timeout_seconds <= 15.0):
            raise ValueError("quota store timeout_seconds must be between 0.1 and 15.0")
        self.timeout_seconds = float(timeout_seconds)
        if client_hmac_key is not None and len(client_hmac_key) != 32:
            raise ValueError("public_admission_identity_key_invalid")
        self._client_hmac_key = client_hmac_key

    @property
    def store_id(self) -> str:
        return f"remotekv:{self.url}"

    def _eval(self, script: str, *args: str):
        payload = json.dumps([
            "EVAL", script, "2", DAILY_QUOTA_COUNTER_KEY, CIRCUIT_BREAKER_STATE_KEY,
            *[str(a) for a in args],
        ], allow_nan=False).encode("utf-8")
        request = urllib.request.Request(
            self.url,
            data=payload,
            method="POST",
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                if getattr(response, "status", 200) != 200:
                    raise QuotaStoreUnavailable("remote quota store returned non-200 status")
                raw = response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise QuotaStoreUnavailable("remote quota store unavailable") from error
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise QuotaStoreUnavailable("remote quota store returned invalid JSON") from error
        if not isinstance(body, dict) or body.get("error") or "result" not in body:
            raise QuotaStoreUnavailable("remote quota store rejected operation")
        return body["result"]

    def init_admission(self, daily_limit: int, global_rpm: int, client_rpm: int) -> bytes:
        from hashlib import sha256
        policy_json = json.dumps([daily_limit, global_rpm, client_rpm])
        expected_fp = sha256(self._client_hmac_key).hexdigest() if self._client_hmac_key else ""
        candidate_hex = "" if self._client_hmac_key else secrets.token_hex(32)
        res = self._eval(_ADMISSION_INIT_LUA, policy_json, expected_fp, candidate_hex)
        if not isinstance(res, list) or len(res) < 2:
            raise QuotaStoreUnavailable("malformed admission init response")
        if res[0] == "ERR":
            if res[1] in {"public_admission_identity_key_missing", "public_admission_identity_key_invalid"}:
                raise ValueError(res[1])
            raise QuotaStoreUnavailable(str(res[1]))
        if res[0] != "OK":
            raise QuotaStoreUnavailable("unexpected admission init result")
        if self._client_hmac_key is not None:
            return self._client_hmac_key
        key_hex = str(res[1])
        try:
            key = bytes.fromhex(key_hex)
        except ValueError as error:
            raise QuotaStoreUnavailable("corrupt admission identity key") from error
        if len(key) != 32:
            raise ValueError("public_admission_identity_key_invalid")
        return key

    def reserve_admission(self, identity: str, policy: tuple[int, int, int],
                          now_time: float, day_str: str) -> tuple[bool, str | None, float]:
        policy_json = json.dumps(list(policy))
        res = self._eval(
            _ADMISSION_RESERVE_LUA,
            policy_json,
            identity,
            repr(float(now_time)),
            day_str,
            str(policy[0]),
            str(policy[1]),
            str(policy[2]),
        )
        if not isinstance(res, list) or len(res) < 2:
            raise QuotaStoreUnavailable("malformed admission reserve response")
        if res[0] == "ERR":
            if res[1] == "public_admission_policy_changed":
                raise ValueError("public_admission_policy_changed")
            raise QuotaStoreUnavailable(str(res[1]))
        if res[0] == "DENY" and len(res) >= 3:
            return False, str(res[1]), float(res[2])
        if res[0] == "OK":
            return True, None, 0.0
        raise QuotaStoreUnavailable("unexpected admission reserve result")

    def init_provider_quota(self, scope: str, policy_identity: str) -> None:
        res = self._eval(_PROVIDER_INIT_LUA, scope, policy_identity)
        if res != "OK":
            raise QuotaStoreUnavailable("provider quota init failed")

    def reserve_provider_quota(self, scope: str, policy_identity: str, policy: dict,
                               input_tokens: int, total_tokens: int, lease_seconds: int,
                               now_time: float, day_str: str,
                               reset_after: float) -> tuple[str | None, float, str | None]:
        from .quota import QuotaStateError
        res = self._eval(
            _PROVIDER_RESERVE_LUA,
            scope,
            policy_identity,
            str(policy["requests_per_minute"]),
            "" if policy["input_tokens_per_minute"] is None else str(policy["input_tokens_per_minute"]),
            "" if policy["requests_per_day"] is None else str(policy["requests_per_day"]),
            "" if policy["total_tokens_per_day"] is None else str(policy["total_tokens_per_day"]),
            str(policy["max_in_flight"]),
            str(input_tokens),
            str(total_tokens),
            str(lease_seconds),
            repr(float(now_time)),
            day_str,
            repr(float(reset_after)),
            uuid4().hex,
        )
        if not isinstance(res, list) or len(res) < 2:
            raise QuotaStoreUnavailable("malformed provider reserve response")
        if res[0] == "ERR":
            if res[1] == "policy_changed":
                raise QuotaStateError("quota policy changed; restart stale worker")
            raise QuotaStoreUnavailable(str(res[1]))
        if res[0] == "WAIT" and len(res) >= 3:
            return None, float(res[1]), str(res[2])
        if res[0] == "OK":
            return str(res[1]), 0.0, None
        raise QuotaStoreUnavailable("unexpected provider reserve result")

    def finish_provider_quota(self, scope: str, reservation: str,
                              actual_input: int | None, actual_total: int | None,
                              day_str: str) -> None:
        res = self._eval(
            _PROVIDER_FINISH_LUA,
            scope,
            reservation,
            "" if actual_input is None else str(actual_input),
            "" if actual_total is None else str(actual_total),
            day_str,
        )
        if res != "OK":
            raise QuotaStoreUnavailable("provider quota finish failed")

    def observe_provider_quota(self, scope: str, observations: list[dict], observed_at: float) -> None:
        payload = json.dumps([[item["kind"], item["value"]] for item in observations])
        res = self._eval(_PROVIDER_OBSERVE_LUA, scope, payload, repr(float(observed_at)))
        if res != "OK":
            raise QuotaStoreUnavailable("provider quota observe failed")

    def snapshot_provider_quota(self, scope: str, now_time: float, day_fn) -> dict:
        res = self._eval(_PROVIDER_SNAPSHOT_LUA, scope)
        if isinstance(res, list) and res and res[0] == "ERR":
            raise QuotaStoreUnavailable(str(res[1]))
        if not isinstance(res, str):
            raise QuotaStoreUnavailable("malformed provider snapshot response")
        try:
            state = json.loads(res)
        except json.JSONDecodeError as error:
            raise QuotaStoreUnavailable("corrupt provider snapshot payload") from error
        now = max(now_time, float(state.get("last_seen", 0.0)))
        day, _ = day_fn(now)
        minute = [row for row in state.get("minute", []) if float(row[1]) > now - 60]
        leases = [u for u in (state.get("leases") or {}).values() if float(u) > now]
        same_day = state.get("day") == day
        result = {
            "day": day,
            "reserved_attempts_today": int(state.get("daily_attempts", 0)) if same_day else 0,
            "accounted_tokens_today": int(state.get("daily_tokens", 0)) if same_day else 0,
            "reserved_attempts_last_minute": len(minute),
            "accounted_input_tokens_last_minute": sum(int(row[2]) for row in minute),
            "in_flight": len(leases),
        }
        obs = state.get("observations") or {}
        if obs:
            result["observed_provider_limits"] = obs
        return result

    def init_circuit(self, endpoint: str) -> None:
        res = self._eval(_CIRCUIT_INIT_LUA, endpoint)
        if res != "OK":
            raise QuotaStoreUnavailable("circuit init failed")

    def acquire_circuit(self, endpoint: str, timeout: float, now_time: float) -> tuple[bool, int, float, str]:
        res = self._eval(_CIRCUIT_ACQUIRE_LUA, endpoint, repr(float(timeout)), repr(float(now_time)))
        if not isinstance(res, list) or len(res) < 3:
            raise QuotaStoreUnavailable("malformed circuit acquire response")
        if res[0] == "ERR":
            raise QuotaStoreUnavailable(str(res[1]))
        if res[0] == "COOL":
            return False, 0, float(res[1]), str(res[2])
        if res[0] == "OK":
            return True, int(res[1]), 0.0, str(res[2])
        raise QuotaStoreUnavailable("unexpected circuit acquire result")

    def check_circuit(self, endpoint: str, generation: int, now_time: float) -> tuple[bool, float, str]:
        res = self._eval(_CIRCUIT_CHECK_LUA, endpoint, str(generation), repr(float(now_time)))
        if not isinstance(res, list) or len(res) < 3:
            raise QuotaStoreUnavailable("malformed circuit check response")
        if res[0] == "ERR":
            raise QuotaStoreUnavailable(str(res[1]))
        if res[0] == "COOL":
            return False, float(res[1]), str(res[2])
        if res[0] == "OK":
            return True, 0.0, ""
        raise QuotaStoreUnavailable("unexpected circuit check result")

    def failed_circuit(self, endpoint: str, generation: int, *, overloaded: bool,
                       rate_limited: bool, retry_after: float | None,
                       cooldown: float, maximum: float, now_time: float) -> None:
        res = self._eval(
            _CIRCUIT_FAILED_LUA,
            endpoint,
            str(generation),
            "1" if overloaded else "0",
            "1" if rate_limited else "0",
            "" if retry_after is None else repr(float(retry_after)),
            repr(float(cooldown)),
            repr(float(maximum)),
            repr(float(now_time)),
        )
        if res != "OK":
            raise QuotaStoreUnavailable("circuit failed update rejected")

    def succeeded_circuit(self, endpoint: str, generation: int) -> None:
        res = self._eval(_CIRCUIT_SUCCEEDED_LUA, endpoint, str(generation))
        if res != "OK":
            raise QuotaStoreUnavailable("circuit succeeded update rejected")

    def abandon_circuit(self, endpoint: str, generation: int) -> None:
        res = self._eval(_CIRCUIT_ABANDON_LUA, endpoint, str(generation))
        if res != "OK":
            raise QuotaStoreUnavailable("circuit abandon update rejected")

    def cooldown_status_circuit(self, endpoint: str) -> tuple[float, float, str]:
        res = self._eval(_CIRCUIT_STATUS_LUA, endpoint)
        if not isinstance(res, list) or len(res) < 3:
            raise QuotaStoreUnavailable("malformed circuit status response")
        if res[0] == "ERR":
            raise QuotaStoreUnavailable(str(res[1]))
        return float(res[0]), float(res[1]), str(res[2])


def is_ephemeral_host_required(environ: dict[str, str] | None = None) -> bool:
    """Return True when deployment runs on an ephemeral host requiring RemoteKV."""
    import os
    env = os.environ if environ is None else environ
    explicit = (env.get("CAMPUSAI_REQUIRE_REMOTE_KV") or "").strip().lower()
    if explicit in {"1", "true", "yes"}:
        return True
    return (env.get("RENDER") or "").strip().lower() == "true"


def build_quota_store_from_env(
    environ: dict[str, str] | None = None,
    *,
    admission_root: Path | str | None = None,
    provider_path: Path | str | None = None,
    circuit_path: Path | str | None = None,
    allow_insecure_loopback: bool = False,
) -> QuotaStore:
    """Return RemoteKVQuotaStore when QUOTA_STORE_URL/TOKEN are set, else SQLiteQuotaStore."""
    import os
    env = os.environ if environ is None else environ
    url = (env.get("QUOTA_STORE_URL") or "").strip()
    token = (env.get("QUOTA_STORE_TOKEN") or "").strip()
    ephemeral_required = is_ephemeral_host_required(env)
    if url or token or ephemeral_required:
        if not url or not token:
            msg = ("RemoteKVQuotaStore is mandatory on ephemeral hosts; set QUOTA_STORE_URL and QUOTA_STORE_TOKEN"
                   if ephemeral_required else "Both QUOTA_STORE_URL and QUOTA_STORE_TOKEN are required")
            raise QuotaStoreUnavailable(msg)
        hmac_hex = (env.get("CAMPUSAI_CLIENT_HMAC_KEY") or "").strip()
        hmac_bytes = None
        if hmac_hex:
            try:
                hmac_bytes = bytes.fromhex(hmac_hex)
            except ValueError as error:
                raise QuotaStoreUnavailable("CAMPUSAI_CLIENT_HMAC_KEY must be 64 hex characters") from error
            if len(hmac_bytes) != 32:
                raise QuotaStoreUnavailable("CAMPUSAI_CLIENT_HMAC_KEY must be 32 bytes (64 hex chars)")
        return RemoteKVQuotaStore(
            url,
            token,
            allow_insecure_loopback=allow_insecure_loopback,
            client_hmac_key=hmac_bytes,
        )
    return SQLiteQuotaStore(
        admission_root=admission_root,
        provider_path=provider_path,
        circuit_path=circuit_path,
    )


__all__ = [
    "CIRCUIT_BREAKER_STATE_KEY",
    "DAILY_QUOTA_COUNTER_KEY",
    "QuotaStore",
    "QuotaStoreUnavailable",
    "RemoteKVQuotaStore",
    "SQLiteQuotaStore",
    "build_quota_store_from_env",
    "is_ephemeral_host_required",
]
