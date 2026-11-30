"""Empirically measure RemoteKVQuotaStore command budget against Upstash Free."""
from __future__ import annotations

from contextlib import contextmanager
from io import BytesIO
import json
import re
import urllib.request
from unittest.mock import patch

from campusai.deployment.uet_admission import AdmissionDenied, DurableQueryAdmission
from campusai.llm.client import GeminiClient, LLMResponseError
from campusai.llm.quota import QuotaGovernor, QuotaPolicy
from campusai.llm.quota_store import RemoteKVQuotaStore

_REDIS_CALL_PATTERN = re.compile(r"redis\.call\(")


def count_lua_redis_calls(script: str) -> int:
    """Count static redis.call(...) invocations inside a Lua script."""
    return len(_REDIS_CALL_PATTERN.findall(script))


@contextmanager
def _stub_gemini_urlopen():
    real_urlopen = urllib.request.urlopen

    class _FakeResp:
        def __init__(self, payload: dict):
            self.status = 200
            self.headers = {}
            self._buf = BytesIO(json.dumps(payload).encode("utf-8"))

        def read(self, *args):
            return self._buf.read(*args)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def dispatch_urlopen(req, *args, **kwargs):
        url = getattr(req, "full_url", str(req))
        if "generativelanguage.googleapis.com" in url:
            return _FakeResp({
                "candidates": [{"content": {"parts": [{"text": "{}"}]}}],
                "usageMetadata": {"promptTokenCount": 500, "candidatesTokenCount": 120, "totalTokenCount": 620},
            })
        return real_urlopen(req, *args, **kwargs)

    with patch("urllib.request.urlopen", side_effect=dispatch_urlopen):
        yield


def measure_remote_kv_command_budget(
    kv_url: str,
    kv_token: str,
    *,
    allow_insecure_loopback: bool = True,
    daily_limit: int = 300,
    client_rpm: int = 5,
    upstash_monthly_limit: int = 500_000,
) -> dict:
    """Measure exact EVAL requests and internal Lua redis.call operations per flow.

    Intercepts only Gemini HTTP calls with a local response stub while running
    real RemoteKVQuotaStore Lua scripts over the HTTP KV endpoint.
    """
    trace: list[tuple[str, int]] = []

    class InstrumentedKVStore(RemoteKVQuotaStore):
        def _eval(self, script: str, *args: str):
            result = super()._eval(script, *args)
            trace.append((script, count_lua_redis_calls(script)))
            return result

    store = InstrumentedKVStore(kv_url, kv_token, allow_insecure_loopback=allow_insecure_loopback)

    def summarize(phase: str, start_idx: int) -> dict:
        items = trace[start_idx:]
        return {
            "phase": phase,
            "eval_commands": len(items),
            "lua_redis_calls_static": sum(n for _, n in items),
        }

    i0 = len(trace)
    admission = DurableQueryAdmission(None, daily_limit=daily_limit, global_rpm=10, client_rpm=client_rpm, store=store)
    policy = QuotaPolicy(requests_per_minute=0, input_tokens_per_minute=250_000, requests_per_day=500, max_in_flight=1)
    governor = QuotaGovernor(None, "uet-budget-scope", policy, store=store)
    client = GeminiClient(
        "fixture-placeholder",
        model="gemini-2.5-flash-lite",
        generation_config={"maxOutputTokens": 512},
        cache=None,
        max_retries=0,
        quota_governor=governor,
        overload_circuit_store=store,
    )
    startup = summarize("cold_boot_init", i0)

    try:
        with _stub_gemini_urlopen():
            # Healthy single-call request (no repair)
            i1 = len(trace)
            admission.reserve("203.0.113.10")
            client.generate_json("hello", schema={"type": "object"})
            healthy_1_call = summarize("healthy_query_0_repair", i1)

            # Request with 1 repair (2 provider attempts)
            i2 = len(trace)
            admission.reserve("203.0.113.10")
            client.generate_json("hello", schema={"type": "object"})
            try:
                client.generate_json("repair", schema={"type": "object"})
            except LLMResponseError:
                pass
            query_1_repair = summarize("query_with_1_repair", i2)

        # Client rate-limit rejected request (admission DENY only)
        denied = False
        for _ in range(client_rpm + 2):
            try:
                admission.reserve("203.0.113.11")
            except AdmissionDenied:
                denied = True
                break
        denied_trace_start = len(trace) - 1 if denied else len(trace)
        rate_limited = summarize("rate_limit_denied_429", denied_trace_start)
    finally:
        client.close()

    # Projection for 300 queries/day * 30 days = 9,000 queries/month (80% 0-repair, 20% 1-repair, 30 cold boots/mo)
    monthly_eval = (
        30 * startup["eval_commands"]
        + 7200 * healthy_1_call["eval_commands"]
        + 1800 * query_1_repair["eval_commands"]
    )
    monthly_internal_lua = (
        30 * startup["lua_redis_calls_static"]
        + 7200 * healthy_1_call["lua_redis_calls_static"]
        + 1800 * query_1_repair["lua_redis_calls_static"]
    )
    return {
        "kind": "remote_kv_command_budget_measurement",
        "upstash_monthly_limit": upstash_monthly_limit,
        "upstash_billing_note": "Upstash bills 1 command per EVAL HTTP call; lua_redis_calls_static also reported as conservative upper bound.",
        "phases": {
            "cold_boot_init": startup,
            "healthy_query_0_repair": healthy_1_call,
            "query_with_1_repair": query_1_repair,
            "rate_limit_denied_429": rate_limited,
        },
        "monthly_projection_300_rpd": {
            "assumed_queries_per_month": 9000,
            "assumed_repair_rate": 0.2,
            "assumed_cold_boots_per_month": 30,
            "projected_billed_eval_commands": monthly_eval,
            "pct_of_upstash_free_limit": round(100.0 * monthly_eval / upstash_monthly_limit, 2),
            "projected_internal_lua_calls_upper_bound": monthly_internal_lua,
            "within_upstash_free_limit_billed": monthly_eval < upstash_monthly_limit,
        },
    }
