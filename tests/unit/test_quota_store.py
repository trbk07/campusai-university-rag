"""Unit and multi-process restart durability tests for H2 QuotaStore backends.

Exercises SQLiteQuotaStore and RemoteKVQuotaStore (Upstash-compatible HTTP REST
EVAL over loopback) with zero external cloud calls or provider requests.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

from campusai.deployment.uet_admission import AdmissionDenied, DurableQueryAdmission
from campusai.deployment.uet_ingress import public_uet_ingress
from campusai.llm.client import GeminiClient, LLMProviderError
from campusai.llm.overload import OverloadCircuit, ProviderCoolingDown
from campusai.llm.quota import QuotaExceeded, QuotaGovernor, QuotaPolicy, QuotaStateError
from campusai.llm import quota_store as qs


class _PersistentRESTKV:
    """Minimal atomic Upstash-REST-compatible KV backed by a local file for tests."""

    def __init__(self, db_path: Path, token: str) -> None:
        self.db_path = db_path
        self.token = token
        self.lock = threading.Lock()
        self.force_error = False
        self.force_bad_json = False
        with sqlite3.connect(self.db_path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT NOT NULL, field TEXT NOT NULL, val TEXT NOT NULL, PRIMARY KEY(k, field))")

    def keys(self) -> set[str]:
        with sqlite3.connect(self.db_path) as db:
            return {row[0] for row in db.execute("SELECT DISTINCT k FROM kv").fetchall()}

    def all_bytes(self) -> bytes:
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute("SELECT k, field, val FROM kv").fetchall()
        return json.dumps(rows).encode("utf-8")

    def _hget(self, db, key: str, field: str) -> str | None:
        row = db.execute("SELECT val FROM kv WHERE k=? AND field=?", (key, field)).fetchone()
        return row[0] if row else None

    def _hset(self, db, key: str, field: str, val: str) -> None:
        db.execute("INSERT INTO kv VALUES (?,?,?) ON CONFLICT(k, field) DO UPDATE SET val=excluded.val",
                   (key, field, val))

    def eval_cmd(self, script: str, numkeys: str, k1: str, k2: str, *args: str):
        assert numkeys == "2"
        assert k1 == qs.DAILY_QUOTA_COUNTER_KEY
        assert k2 == qs.CIRCUIT_BREAKER_STATE_KEY
        with self.lock, sqlite3.connect(self.db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            if script == qs._ADMISSION_INIT_LUA:
                policy_json, expected_fp, candidate_hex = args
                existing_policy = self._hget(db, k1, "admission:policy")
                existing_fp = self._hget(db, k1, "admission:hmac_fp")
                existing_hex = self._hget(db, k1, "admission:hmac_hex")
                if expected_fp:
                    if existing_fp and existing_fp != expected_fp:
                        return ["ERR", "public_admission_identity_key_invalid"]
                    if not existing_fp:
                        self._hset(db, k1, "admission:hmac_fp", expected_fp)
                else:
                    if existing_policy and not existing_hex:
                        return ["ERR", "public_admission_identity_key_missing"]
                    if not existing_hex:
                        self._hset(db, k1, "admission:hmac_hex", candidate_hex)
                        existing_hex = candidate_hex
                if not existing_policy:
                    self._hset(db, k1, "admission:policy", policy_json)
                    self._hset(db, k1, "admission:last_seen", "0")
                    self._hset(db, k1, "admission:day", "")
                    self._hset(db, k1, "admission:daily_count", "0")
                    self._hset(db, k1, "admission:requests", "[]")
                else:
                    self._hset(db, k1, "admission:policy", policy_json)
                db.commit()
                return ["OK", existing_hex or ""]

            if script == qs._ADMISSION_RESERVE_LUA:
                expected_policy, identity, req_now_s, req_day, daily_s, global_s, client_s = args
                stored_policy = self._hget(db, k1, "admission:policy")
                if not stored_policy:
                    return ["ERR", "public_admission_uninitialized"]
                if stored_policy != expected_policy:
                    return ["ERR", "public_admission_policy_changed"]
                req_now = float(req_now_s)
                last_seen = float(self._hget(db, k1, "admission:last_seen") or "0")
                now = max(req_now, last_seen)
                stored_day = self._hget(db, k1, "admission:day") or ""
                daily_count = int(self._hget(db, k1, "admission:daily_count") or "0")
                if stored_day != req_day:
                    stored_day = req_day
                    daily_count = 0
                reqs = json.loads(self._hget(db, k1, "admission:requests") or "[]")
                minute = [[float(r[0]), r[1]] for r in reqs if float(r[0]) > now - 60.0]
                own = [r[0] for r in minute if r[1] == identity]
                daily_limit, global_rpm, client_rpm = int(daily_s), int(global_s), int(client_s)
                delays = []
                if daily_count >= daily_limit:
                    delays.append((86400.0 - (now % 86400.0), "daily_budget"))
                if len(minute) >= global_rpm:
                    delays.append((minute[-global_rpm][0] + 60.0 - now, "global_rate"))
                if len(own) >= client_rpm:
                    delays.append((own[-client_rpm] + 60.0 - now, "client_rate"))
                self._hset(db, k1, "admission:last_seen", repr(now))
                self._hset(db, k1, "admission:day", stored_day)
                if delays:
                    delay, reason = max(delays)
                    self._hset(db, k1, "admission:daily_count", str(daily_count))
                    self._hset(db, k1, "admission:requests", json.dumps(minute))
                    db.commit()
                    return ["DENY", reason, repr(delay + max(0.0, now - req_now))]
                daily_count += 1
                minute.append([now, identity])
                self._hset(db, k1, "admission:daily_count", str(daily_count))
                self._hset(db, k1, "admission:requests", json.dumps(minute))
                db.commit()
                return ["OK", "admitted", "0"]

            if script == qs._PROVIDER_INIT_LUA:
                scope, policy_id = args
                field = f"provider:{scope}"
                raw = self._hget(db, k1, field)
                state = json.loads(raw) if raw else {
                    "policy": policy_id, "last_seen": 0, "next_start": 0, "day": "",
                    "daily_attempts": 0, "daily_tokens": 0, "minute": [], "leases": {}, "observations": {},
                }
                state["policy"] = policy_id
                self._hset(db, k1, field, json.dumps(state))
                db.commit()
                return "OK"

            if script == qs._PROVIDER_RESERVE_LUA:
                (scope, policy_id, rpm_s, itpm_s, rpd_s, ttd_s, flight_s,
                 in_s, tot_s, lease_s, req_now_s, req_day, reset_s, rid) = args
                field = f"provider:{scope}"
                raw = self._hget(db, k1, field)
                if not raw:
                    return ["ERR", "quota_uninitialized"]
                state = json.loads(raw)
                if state["policy"] != policy_id:
                    return ["ERR", "policy_changed"]
                req_now = float(req_now_s)
                now = max(req_now, float(state.get("last_seen", 0.0)))
                if state.get("day", "") != req_day:
                    state["day"] = req_day
                    state["daily_attempts"] = 0
                    state["daily_tokens"] = 0
                minute = [row for row in state.get("minute", []) if float(row[1]) > now - 60.0]
                leases = {k: float(v) for k, v in (state.get("leases") or {}).items() if float(v) > now}
                lease_times = sorted(leases.values())
                rpm = int(rpm_s)
                itpm = int(itpm_s) if itpm_s else None
                rpd = int(rpd_s) if rpd_s else None
                ttd = int(ttd_s) if ttd_s else None
                max_flight = int(flight_s)
                in_tok, tot_tok, lease_sec = int(in_s), int(tot_s), int(lease_s)
                reset_after = float(reset_s)
                delays = [(max(0.0, float(state.get("next_start", 0.0)) - now), "rpm_spacing")]
                if rpm and len(minute) >= rpm:
                    delays.append((float(minute[-rpm][1]) + 60.0 - now, "rpm"))
                if itpm is not None:
                    used = sum(int(r[2]) for r in minute)
                    for r in minute:
                        if used + in_tok <= itpm:
                            break
                        used -= int(r[2])
                        delays.append((float(r[1]) + 60.0 - now, "input_tpm"))
                if rpd is not None and int(state.get("daily_attempts", 0)) >= rpd:
                    delays.append((reset_after, "rpd"))
                if ttd is not None and int(state.get("daily_tokens", 0)) + tot_tok > ttd:
                    delays.append((reset_after, "total_tpd"))
                if len(lease_times) >= max_flight:
                    delays.append((lease_times[-max_flight] - now, "in_flight"))
                delay, reason = max(delays)
                state["minute"] = minute
                state["leases"] = leases
                if delay > 0.0:
                    self._hset(db, k1, field, json.dumps(state))
                    db.commit()
                    return ["WAIT", repr(delay + max(0.0, now - req_now)), reason]
                state["daily_attempts"] = int(state.get("daily_attempts", 0)) + 1
                state["daily_tokens"] = int(state.get("daily_tokens", 0)) + tot_tok
                minute.append([rid, now, in_tok, tot_tok])
                leases[rid] = now + lease_sec
                state["last_seen"] = now
                state["next_start"] = now + (60.0 / rpm if rpm else 0.0)
                self._hset(db, k1, field, json.dumps(state))
                db.commit()
                return ["OK", rid, "0"]

            if script == qs._PROVIDER_FINISH_LUA:
                scope, rid, act_in_s, act_tot_s, req_day = args
                field = f"provider:{scope}"
                raw = self._hget(db, k1, field)
                if not raw:
                    return "OK"
                state = json.loads(raw)
                (state.get("leases") or {}).pop(rid, None)
                act_in = int(act_in_s) if act_in_s else None
                act_tot = int(act_tot_s) if act_tot_s else None
                for row in state.get("minute", []):
                    if row[0] == rid:
                        old_in, old_tot = int(row[2]), int(row[3])
                        new_in = max(old_in, act_in or 0)
                        new_tot = max(old_tot, act_tot or 0, act_in or 0)
                        row[2], row[3] = new_in, new_tot
                        if state.get("day") == req_day and new_tot > old_tot:
                            state["daily_tokens"] = int(state.get("daily_tokens", 0)) + (new_tot - old_tot)
                        break
                self._hset(db, k1, field, json.dumps(state))
                db.commit()
                return "OK"

            if script == qs._PROVIDER_OBSERVE_LUA:
                scope, obs_json, observed_at_s = args
                field = f"provider:{scope}"
                raw = self._hget(db, k1, field)
                if not raw:
                    return ["ERR", "quota_uninitialized"]
                state = json.loads(raw)
                obs = state.setdefault("observations", {})
                for kind, value in json.loads(obs_json):
                    obs[kind] = {"value": value, "observed_at": float(observed_at_s)}
                self._hset(db, k1, field, json.dumps(state))
                db.commit()
                return "OK"

            if script == qs._PROVIDER_SNAPSHOT_LUA:
                scope = args[0]
                raw = self._hget(db, k1, f"provider:{scope}")
                return raw if raw else ["ERR", "quota_uninitialized"]

            if script == qs._CIRCUIT_INIT_LUA:
                field = f"circuit:{args[0]}"
                if not self._hget(db, k2, field):
                    self._hset(db, k2, field, json.dumps({
                        "failures": 0, "until_ts": 0, "probe_until": 0,
                        "generation": 0, "error_code": "provider_overloaded",
                    }))
                    db.commit()
                return "OK"

            if script == qs._CIRCUIT_ACQUIRE_LUA:
                endpoint, timeout_s, now_s = args
                field = f"circuit:{endpoint}"
                raw = self._hget(db, k2, field)
                if not raw:
                    return ["ERR", "circuit_uninitialized"]
                state = json.loads(raw)
                now = float(now_s)
                limit = max(float(state["until_ts"]), float(state["probe_until"]))
                if limit > now:
                    return ["COOL", repr(limit - now), state["error_code"]]
                if int(state["failures"]) > 0:
                    state["probe_until"] = now + float(timeout_s) + 5.0
                    state["generation"] = int(state["generation"]) + 1
                    self._hset(db, k2, field, json.dumps(state))
                    db.commit()
                return ["OK", str(state["generation"]), ""]

            if script == qs._CIRCUIT_CHECK_LUA:
                endpoint, gen_s, now_s = args
                raw = self._hget(db, k2, f"circuit:{endpoint}")
                if not raw:
                    return ["ERR", "circuit_uninitialized"]
                state = json.loads(raw)
                now = float(now_s)
                if int(state["generation"]) != int(gen_s) or float(state["until_ts"]) > now:
                    return ["COOL", repr(max(float(state["until_ts"]), float(state["probe_until"])) - now),
                            state["error_code"]]
                return ["OK", "0", ""]

            if script == qs._CIRCUIT_FAILED_LUA:
                endpoint, gen_s, ov_s, rl_s, ra_s, cd_s, max_s, now_s = args
                field = f"circuit:{endpoint}"
                raw = self._hget(db, k2, field)
                if not raw:
                    return ["ERR", "circuit_uninitialized"]
                state = json.loads(raw)
                now, cooldown, maximum = float(now_s), float(cd_s), float(max_s)
                overloaded, rate_limited = ov_s == "1", rl_s == "1"
                retry_after = float(ra_s) if ra_s else 0.0
                if overloaded or rate_limited:
                    failures = int(state["failures"]) + 1
                    delay = min(maximum, cooldown * (2 ** min(failures - 1, 20)))
                    delay = max(delay, retry_after)
                    state["failures"] = failures
                    state["until_ts"] = max(float(state["until_ts"]), now + delay)
                    state["probe_until"] = 0
                    state["generation"] = int(state["generation"]) + 1
                    state["error_code"] = "provider_rate_limited" if rate_limited else "provider_overloaded"
                elif int(state["generation"]) == int(gen_s) and int(state["failures"]) > 0:
                    state["until_ts"] = now + cooldown
                    state["probe_until"] = 0
                self._hset(db, k2, field, json.dumps(state))
                db.commit()
                return "OK"

            if script == qs._CIRCUIT_SUCCEEDED_LUA:
                endpoint, gen_s = args
                field = f"circuit:{endpoint}"
                raw = self._hget(db, k2, field)
                if raw:
                    state = json.loads(raw)
                    if int(state["generation"]) == int(gen_s):
                        state.update(failures=0, until_ts=0, probe_until=0)
                        self._hset(db, k2, field, json.dumps(state))
                        db.commit()
                return "OK"

            if script == qs._CIRCUIT_ABANDON_LUA:
                endpoint, gen_s = args
                field = f"circuit:{endpoint}"
                raw = self._hget(db, k2, field)
                if raw:
                    state = json.loads(raw)
                    if int(state["generation"]) == int(gen_s):
                        state["probe_until"] = 0
                        self._hset(db, k2, field, json.dumps(state))
                        db.commit()
                return "OK"

            if script == qs._CIRCUIT_STATUS_LUA:
                raw = self._hget(db, k2, f"circuit:{args[0]}")
                if not raw:
                    return ["ERR", "circuit_uninitialized"]
                state = json.loads(raw)
                return [repr(float(state["until_ts"])), repr(float(state["probe_until"])), state["error_code"]]

            raise AssertionError("Unexpected Lua script")


def _start_kv_server(kv: _PersistentRESTKV):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_POST(self):
            if self.headers.get("Authorization") != f"Bearer {kv.token}":
                self.send_response(401)
                self.end_headers()
                return
            if kv.force_error:
                self.send_response(500)
                self.end_headers()
                return
            if kv.force_bad_json:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{not-json")
                return
            length = int(self.headers.get("Content-Length", "0"))
            cmd = json.loads(self.rfile.read(length).decode("utf-8"))
            assert cmd[0] == "EVAL"
            result = kv.eval_cmd(*cmd[1:])
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"result": result}).encode("utf-8"))

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def test_env_selection_and_fail_closed_validation(tmp_path):
    default_store = qs.build_quota_store_from_env({}, admission_root=tmp_path)
    assert isinstance(default_store, qs.SQLiteQuotaStore)

    with pytest.raises(qs.QuotaStoreUnavailable):
        qs.build_quota_store_from_env({"QUOTA_STORE_URL": "https://kv.example.test"})
    with pytest.raises(qs.QuotaStoreUnavailable):
        qs.build_quota_store_from_env({"QUOTA_STORE_TOKEN": "tok"})
    with pytest.raises(qs.QuotaStoreUnavailable):
        qs.RemoteKVQuotaStore("http://kv.example.test", "tok")

    remote = qs.build_quota_store_from_env(
        {
            "QUOTA_STORE_URL": "https://kv.example.test",
            "QUOTA_STORE_TOKEN": "secret-token",
            "CAMPUSAI_CLIENT_HMAC_KEY": "ab" * 32,
        }
    )
    assert isinstance(remote, qs.RemoteKVQuotaStore)


def test_remotekv_admission_provider_circuit_and_two_key_privacy(tmp_path):
    kv = _PersistentRESTKV(tmp_path / "kv.sqlite3", "test-token")
    server, url = _start_kv_server(kv)
    try:
        store = qs.RemoteKVQuotaStore(url, "test-token", allow_insecure_loopback=True)

        # Atomic concurrent admission enforces daily_limit=3 across 8 threads.
        gate = DurableQueryAdmission(None, daily_limit=3, global_rpm=10, client_rpm=5, store=store)
        def try_admit(idx: int) -> bool:
            try:
                gate.reserve(f"192.0.2.{idx + 1}")
                return True
            except AdmissionDenied:
                return False

        with ThreadPoolExecutor(max_workers=8) as pool:
            assert sum(pool.map(try_admit, range(8))) == 3

        # Policy change preserves usage and rejects stale worker.
        new_gate = DurableQueryAdmission(None, daily_limit=2, global_rpm=10, client_rpm=5, store=store)
        with pytest.raises(ValueError, match="public_admission_policy_changed"):
            gate.reserve("192.0.2.99")
        with pytest.raises(AdmissionDenied, match="daily_budget"):
            new_gate.reserve("192.0.2.99")

        # Provider quota charges initial + repair attempts and releases in-flight on finish.
        gov = QuotaGovernor(None, "uet:remote-test", QuotaPolicy(0, requests_per_day=2, max_in_flight=1),
                            max_wait_seconds=0, store=store)
        r1 = gov.reserve(100, 50, lease_seconds=60)
        with pytest.raises(QuotaExceeded) as busy:
            gov.reserve(100, 50, lease_seconds=60)
        assert busy.value.reason == "in_flight"
        gov.finish(r1, {"promptTokenCount": 120, "totalTokenCount": 170})
        r2 = gov.reserve(100, 50, lease_seconds=60)
        gov.finish(r2)
        with pytest.raises(QuotaExceeded) as daily_cap:
            gov.reserve(100, 50, lease_seconds=60)
        assert daily_cap.value.reason == "rpd"

        # Circuit breaker persists cooldown and error code.
        circuit = OverloadCircuit(None, "https://generativelanguage.googleapis.com/v1beta/models/gemini",
                                  cooldown=60, maximum=300, store=store)
        gen = circuit.acquire(10)
        circuit.failed(gen, overloaded=True, retry_after=90)
        with pytest.raises(ProviderCoolingDown) as cooling:
            circuit.acquire(10)
        assert cooling.value.retry_after_seconds >= 89
        assert cooling.value.provider_error_code == "provider_overloaded"

        # Strictly two keys and zero raw IPs / PII / prompts in persisted KV bytes.
        assert kv.keys() == {qs.DAILY_QUOTA_COUNTER_KEY, qs.CIRCUIT_BREAKER_STATE_KEY}
        raw = kv.all_bytes()
        assert b"192.0.2." not in raw
        assert b"prompt" not in raw and b"answer" not in raw
    finally:
        server.shutdown()
        server.server_close()


def test_remotekv_fails_closed_on_outage_and_corrupt_responses(tmp_path):
    kv = _PersistentRESTKV(tmp_path / "kv.sqlite3", "test-token")
    server, url = _start_kv_server(kv)
    try:
        store = qs.RemoteKVQuotaStore(url, "test-token", allow_insecure_loopback=True, timeout_seconds=0.5)
        gate = DurableQueryAdmission(None, daily_limit=5, store=store)
        app = public_uet_ingress(
            lambda env, start: (start("200 OK", []), [b"{}"]),
            gate,
            host="api.example.test",
            origin="https://ui.example.test",
            trusted_proxy="127.0.0.1",
        )
        gov = QuotaGovernor(None, "uet:outage", QuotaPolicy(15, requests_per_day=5),
                            max_wait_seconds=0, store=store)
        client = GeminiClient("test-key", model="gemini-3.5-flash-lite",
                              generation_config={"maxOutputTokens": 512}, max_retries=0,
                              quota_governor=gov, overload_circuit_store=store)
        # countTokens governor also binds cleanly when path is None.
        assert client.count_tokens_quota_governor.store is store

        kv.force_error = True
        captured = {}
        def start(status, headers, exc_info=None):
            captured["status"] = int(status.split()[0])
            captured["headers"] = dict(headers)
        body = json.loads(b"".join(app({
            "REQUEST_METHOD": "POST",
            "PATH_INFO": "/api/query",
            "REMOTE_ADDR": "127.0.0.1",
            "HTTP_HOST": "api.example.test",
            "HTTP_X_FORWARDED_FOR": "192.0.2.5",
            "HTTP_X_FORWARDED_PROTO": "https",
            "HTTP_ORIGIN": "https://ui.example.test",
        }, start)))
        assert captured["status"] == 503
        assert body["error"] == "admission_unavailable"

        kv.force_error = False
        kv.force_bad_json = True
        with pytest.raises(LLMProviderError, match="unavailable"):
            client.generate("UET CN1?")
    finally:
        server.shutdown()
        server.server_close()


_REMOTE_WORKER = r"""
import json, sys
from campusai.deployment.uet_admission import AdmissionDenied, DurableQueryAdmission
from campusai.llm.overload import OverloadCircuit, ProviderCoolingDown
from campusai.llm.quota import QuotaExceeded, QuotaGovernor, QuotaPolicy
from campusai.llm.quota_store import RemoteKVQuotaStore

url, token, mode = sys.argv[1], sys.argv[2], sys.argv[3]
store = RemoteKVQuotaStore(url, token, allow_insecure_loopback=True)
admission = DurableQueryAdmission(None, daily_limit=3, global_rpm=10, client_rpm=5, store=store)
quota = QuotaGovernor(None, "remote-restart-scope", QuotaPolicy(0, requests_per_day=3),
                      max_wait_seconds=0, store=store)
circuit = OverloadCircuit(None, "remote-restart-endpoint", store=store)
out = {}
if mode == "seed":
    for _ in range(3):
        admission.reserve("198.51.100.7")
        tok = quota.reserve(100, 10, lease_seconds=60)
        quota.finish(tok)
    gen = circuit.acquire(1)
    circuit.failed(gen, overloaded=True, retry_after=120)
elif mode == "verify":
    try:
        admission.reserve("198.51.100.7")
    except AdmissionDenied as exc:
        out["admission_denied"] = exc.reason
    try:
        quota.reserve(100, 10, lease_seconds=60)
    except QuotaExceeded as exc:
        out["provider_denied"] = exc.reason
    try:
        circuit.acquire(1)
    except ProviderCoolingDown as exc:
        out["circuit_denied"] = exc.retry_after_seconds
out["quota"] = quota.snapshot()
out["cooldown"] = circuit.remaining_seconds()
print(json.dumps(out))
"""


def test_remotekv_counters_and_circuit_survive_client_and_kv_server_restart(tmp_path):
    root = Path(__file__).resolve().parents[2]
    env = {**os.environ, "PYTHONPATH": str(root / "src"), "PYTHONUTF8": "1"}
    kv_db = tmp_path / "persisted-kv.sqlite3"

    # First KV server + first client subprocess seed N=3.
    kv1 = _PersistentRESTKV(kv_db, "restart-secret")
    srv1, url1 = _start_kv_server(kv1)
    try:
        res1 = subprocess.run(
            [sys.executable, "-c", _REMOTE_WORKER, url1, "restart-secret", "seed"],
            cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=30,
        )
        before = json.loads(res1.stdout)
    finally:
        srv1.shutdown()
        srv1.server_close()

    # Restart a fresh KV server against the persisted KV store + fresh client subprocess.
    kv2 = _PersistentRESTKV(kv_db, "restart-secret")
    srv2, url2 = _start_kv_server(kv2)
    try:
        res2 = subprocess.run(
            [sys.executable, "-c", _REMOTE_WORKER, url2, "restart-secret", "verify"],
            cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=30,
        )
        after = json.loads(res2.stdout)
        assert kv2.keys() == {qs.DAILY_QUOTA_COUNTER_KEY, qs.CIRCUIT_BREAKER_STATE_KEY}
        assert b"198.51.100.7" not in kv2.all_bytes()
    finally:
        srv2.shutdown()
        srv2.server_close()

    assert before["quota"]["reserved_attempts_today"] == 3
    assert after["quota"]["reserved_attempts_today"] == 3
    assert after["quota"]["accounted_tokens_today"] == 330
    assert after["admission_denied"] == "daily_budget"
    assert after["provider_denied"] == "rpd"
    assert after["circuit_denied"] > 0
    assert 0 < after["cooldown"] <= before["cooldown"]


def test_ephemeral_host_requires_remotekv_and_refuses_sqlite_fallback(tmp_path, monkeypatch):
    from campusai.llm.factory import create_llm
    from scripts.operations import uet_public

    with pytest.raises(qs.QuotaStoreUnavailable, match="mandatory on ephemeral hosts"):
        qs.build_quota_store_from_env({"RENDER": "true"}, admission_root=tmp_path)
    with pytest.raises(qs.QuotaStoreUnavailable, match="mandatory on ephemeral hosts"):
        qs.build_quota_store_from_env({"CAMPUSAI_REQUIRE_REMOTE_KV": "true"}, admission_root=tmp_path)

    cfg = tmp_path / "llm.yaml"
    cfg.write_text(
        "llm:\n"
        "  provider: gemini\n"
        "  model: gemini-2.5-flash-lite\n"
        "  api_key_env: GEMINI_API_KEY\n"
        "  max_retries: 0\n"
        "  requests_per_minute: 15\n"
        "  generation_config:\n"
        "    maxOutputTokens: 256\n"
        "  quota:\n"
        "    state_path: q.sqlite3\n"
        "    scope: s\n"
        "  overload_circuit_path: c.sqlite3\n",
        encoding="utf-8",
    )
    with pytest.raises(qs.QuotaStoreUnavailable, match="mandatory on ephemeral hosts"):
        create_llm(cfg, environ={"GEMINI_API_KEY": "fixture-placeholder", "RENDER": "true"}, state_root=tmp_path)

    monkeypatch.setenv("CAMPUSAI_REQUIRE_REMOTE_KV", "true")
    monkeypatch.delenv("QUOTA_STORE_URL", raising=False)
    monkeypatch.delenv("QUOTA_STORE_TOKEN", raising=False)
    with pytest.raises(qs.QuotaStoreUnavailable, match="mandatory on ephemeral hosts"):
        uet_public.build_public_application(
            tmp_path,
            state_root=tmp_path,
            host="api.example.test",
            origin="https://ui.example.test",
            trusted_proxy="127.0.0.1",
            daily_limit=10,
        )


def test_measure_remote_kv_command_budget_within_upstash_free_limit(tmp_path):
    from scripts.operations.measure_kv_command_budget import measure_remote_kv_command_budget

    kv = _PersistentRESTKV(tmp_path / "budget-kv.sqlite3", "budget-kv-lock")
    server, url = _start_kv_server(kv)
    try:
        report = measure_remote_kv_command_budget(url, "budget-kv-lock", allow_insecure_loopback=True)
    finally:
        server.shutdown()
        server.server_close()

    phases = report["phases"]
    assert phases["cold_boot_init"]["eval_commands"] == 3
    assert phases["healthy_query_0_repair"]["eval_commands"] > 0
    assert phases["query_with_1_repair"]["eval_commands"] > phases["healthy_query_0_repair"]["eval_commands"]
    assert phases["rate_limit_denied_429"]["eval_commands"] == 1
    proj = report["monthly_projection_300_rpd"]
    assert proj["within_upstash_free_limit_billed"] is True
    assert proj["projected_billed_eval_commands"] < 500_000
