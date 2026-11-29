"""Actual process restart checks for existing local durable guards.

No provider transport, cloud connection, browser or evaluation question is used.
These tests deliberately do not certify an external KV or ephemeral host.
"""
import json
import os
from pathlib import Path
import subprocess
import sys


WORKER = r'''
from pathlib import Path
from hashlib import sha256
import json,sys
from campusai.deployment.uet_admission import DurableQueryAdmission, AdmissionDenied
from campusai.llm.quota import QuotaGovernor, QuotaPolicy, QuotaExceeded
from campusai.llm.overload import OverloadCircuit, ProviderCoolingDown
state=Path(sys.argv[1]);mode=sys.argv[2]
admission=DurableQueryAdmission(state,daily_limit=3,global_rpm=15,client_rpm=5)
quota=QuotaGovernor(state/'provider.sqlite3','synthetic-restart',
                    QuotaPolicy(0,requests_per_day=3),max_wait_seconds=0)
circuit=OverloadCircuit(state/'circuit.sqlite3','synthetic-endpoint')
result={'identity_fingerprint':sha256(admission.key).hexdigest()}
if mode=='seed':
 for _ in range(3):
  admission.reserve('192.0.2.42')
  token=quota.reserve(100,10,lease_seconds=60)
  # A failed call and a repair are reservations too: finish never refunds.
  quota.finish(token)
 generation=circuit.acquire(1)
 circuit.failed(generation,overloaded=True,retry_after=120)
elif mode=='crash-reserve':
 quota.reserve(100,10,lease_seconds=60)
 # Simulate a worker exiting before finish, without contacting a provider.
elif mode=='verify':
 try:admission.reserve('192.0.2.42')
 except AdmissionDenied as error:result['admission_denied']=error.reason
 try:quota.reserve(100,10,lease_seconds=60)
 except QuotaExceeded as error:result['provider_denied']=error.reason
 try:circuit.acquire(1)
 except ProviderCoolingDown as error:result['circuit_denied']=error.retry_after_seconds
elif mode=='verify-crash':
 try:quota.reserve(100,10,lease_seconds=60)
 except QuotaExceeded as error:result['provider_denied']=error.reason
result['quota']=quota.snapshot()
result['cooldown']=circuit.remaining_seconds()
print(json.dumps(result))
'''


def _run(state, mode):
    root = Path(__file__).resolve().parents[2]
    env = {**os.environ, 'PYTHONPATH': str(root / 'src'), 'PYTHONUTF8': '1'}
    result = subprocess.run([sys.executable, '-c', WORKER, str(state), mode],
                            cwd=root, env=env, capture_output=True, text=True,
                            encoding='utf-8', check=True, timeout=30)
    return json.loads(result.stdout)


def test_all_existing_local_guards_survive_an_actual_process_restart(tmp_path):
    before = _run(tmp_path, 'seed')
    after = _run(tmp_path, 'verify')
    assert after['identity_fingerprint'] == before['identity_fingerprint']
    assert before['quota']['reserved_attempts_today'] == 3
    assert after['quota']['reserved_attempts_today'] == 3
    assert after['quota']['accounted_tokens_today'] == 330
    assert after['admission_denied'] == 'daily_budget'
    assert after['provider_denied'] == 'rpd'
    assert after['circuit_denied'] > 0
    assert 0 < after['cooldown'] <= before['cooldown']
    # Identity is pseudonymous; no client address is retained in the store.
    assert b'192.0.2.42' not in (tmp_path / 'uet-query-admission.sqlite3').read_bytes()


def test_unfinished_reservation_is_still_charged_after_process_exit(tmp_path):
    before = _run(tmp_path, 'crash-reserve')
    after = _run(tmp_path, 'verify-crash')
    assert before['quota']['reserved_attempts_today'] == 1
    assert after['quota']['reserved_attempts_today'] == 1
    assert after['quota']['in_flight'] == 1
    assert after['provider_denied'] == 'in_flight'
