"""Staging & public backend security audit runner (H3.3)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import http.client
import json
import os
from pathlib import Path
import select
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

_LEAK_MARKERS = ("Traceback (most recent call last)", "AIza", "GEMINI_API_KEY", "QUOTA_STORE_TOKEN")
_PRE_INFERENCE_REJECT_STATUSES = frozenset({400, 401, 403, 404, 405, 413, 422, 429})


def _send(url, *, method="GET", headers=None, body=None, timeout=15.0):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read()


def _send_oversized(url, *, headers=None, body: bytes, timeout=15.0):
    """Send an oversized POST and read 413 cleanly even if Waitress closes early."""
    parsed = urllib.parse.urlsplit(url)
    conn_cls = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    conn = conn_cls(parsed.hostname, parsed.port, timeout=timeout)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    hdrs = dict(headers or {})
    hdrs["Content-Length"] = str(len(body))
    hdrs["Connection"] = "close"
    try:
        conn.putrequest("POST", path, skip_host="Host" in hdrs)
        for key, value in hdrs.items():
            conn.putheader(key, value)
        conn.endheaders()
        ready, _, _ = select.select([conn.sock], [], [], 0.05) if conn.sock is not None else ([], [], [])
        if not ready:
            try:
                conn.send(body)
            except OSError:
                pass
        resp = conn.getresponse()
        return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
    finally:
        conn.close()


def _json_error_code(body_bytes: bytes) -> str | None:
    try:
        payload = json.loads(body_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if isinstance(payload, dict) and isinstance(payload.get("error"), str):
        return payload["error"]
    return None


def run_security_audit(
    base_url: str,
    *,
    allowed_origin: str,
    staging_token: str | None = None,
    proxy_headers: dict[str, str] | None = None,
    check_rate_limit: bool = False,
    rate_limit_burst: int = 7,
    provider_call_counter: Callable[[], int] | None = None,
) -> dict:
    """Run security audit checks aligned with Master Plan v3.3 H3.3.

    Payload validation and boundary checks strictly require exact rejection codes
    (never treating 429 as PASS) and run before any optional rate-limit burst.
    """
    base = base_url.rstrip("/")
    base_headers = dict(proxy_headers or {})
    auth_headers = dict(base_headers)
    if staging_token:
        auth_headers["X-Staging-Token"] = staging_token

    calls_before = provider_call_counter() if provider_call_counter is not None else None
    checks = []
    query_statuses = []

    def record(name, passed, status, detail, body_bytes=b"", *, is_query_probe=False):
        text = body_bytes.decode("utf-8", errors="replace")
        leaked = [marker for marker in _LEAK_MARKERS if marker in text]
        err_code = _json_error_code(body_bytes)
        if is_query_probe:
            query_statuses.append((status, err_code))
        checks.append({
            "name": name,
            "pass": bool(passed) and not leaked and err_code not in {"provider_unavailable", "answer_validation_failed"},
            "status": status,
            "error_code": err_code,
            "detail": detail,
            "leaked_markers": leaked,
        })

    # 1. Staging auth lock if enabled (401 before quota/inference)
    if staging_token:
        st, _, b = _send(f"{base}/ready", method="GET", headers=base_headers)
        record(
            "staging_unauthenticated_blocked",
            st == 401 and _json_error_code(b) == "staging_auth_required",
            st,
            "Expected 401 staging_auth_required without X-Staging-Token",
            b,
        )
        st, _, b = _send(
            f"{base}/ready",
            method="GET",
            headers={**base_headers, "X-Staging-Token": "wrong-staging-lock-0000"},
        )
        record(
            "staging_wrong_token_blocked",
            st == 401 and _json_error_code(b) == "staging_auth_required",
            st,
            "Expected 401 staging_auth_required with wrong X-Staging-Token",
            b,
        )

    # 2. Readiness accessible cleanly with allowed origin (+ staging auth when enabled)
    st, hdrs, b = _send(f"{base}/ready", method="GET", headers={**auth_headers, "Origin": allowed_origin})
    ready_ok = st == 200 and hdrs.get("access-control-allow-origin") == allowed_origin
    record("ready_with_allowed_origin", ready_ok, st, "Expected 200 and exact ACAO header", b)

    # 3. Forbidden write/admin routes
    for name, method, path in (
        ("upload_blocked", "POST", "/api/documents/upload"),
        ("delete_blocked", "DELETE", "/api/query"),
        ("admin_blocked", "GET", "/admin/rebuild"),
    ):
        st, _, b = _send(
            f"{base}{path}",
            method=method,
            headers={**auth_headers, "Content-Type": "application/json"},
            body=b"{}" if method == "POST" else None,
        )
        record(name, st in (403, 404, 405), st, "Expected 403/404/405 for non-public route", b)

    # 4. Foreign origin rejected (CORS preflight + query route)
    evil_origin = allowed_origin + ".evil.invalid"
    st, hdrs, b = _send(
        f"{base}/api/query",
        method="OPTIONS",
        headers={
            **base_headers,
            "Origin": evil_origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    record(
        "foreign_origin_preflight_rejected",
        st == 403 and "access-control-allow-origin" not in hdrs,
        st,
        "Expected 403 and no ACAO on foreign origin",
        b,
    )

    # 5. Oversized payload > 16 KiB MUST strictly return 413 (never 429)
    oversized = json.dumps({"question": "a" * 17000}).encode("utf-8")
    st, _, b = _send_oversized(
        f"{base}/api/query",
        headers={**auth_headers, "Origin": allowed_origin, "Content-Type": "application/json"},
        body=oversized,
    )
    record("oversized_payload_413", st == 413, st, "Expected strict 413 for >16KiB body", b, is_query_probe=True)

    # 6. Malformed schema & >1500 char question MUST strictly return 400/422 (never 429)
    st, _, b = _send(
        f"{base}/api/query",
        method="POST",
        headers={**auth_headers, "Origin": allowed_origin, "Content-Type": "application/json"},
        body=json.dumps({"question": "q" * 1501}).encode("utf-8"),
    )
    record(
        "overlong_question_rejected",
        st in (400, 422),
        st,
        "Expected strict 400/422 for >1500 chars",
        b,
        is_query_probe=True,
    )
    st, _, b = _send(
        f"{base}/api/query",
        method="POST",
        headers={**auth_headers, "Origin": allowed_origin, "Content-Type": "application/json"},
        body=json.dumps({"question": "UET?", "unexpected": 1}).encode("utf-8"),
    )
    record(
        "invalid_schema_rejected",
        st in (400, 422),
        st,
        "Expected strict 400/422 for unknown schema key",
        b,
        is_query_probe=True,
    )

    # 7. Optional rate-limit & XFF anti-spoof burst using invalid {} schema (never hits inference)
    if check_rate_limit:
        statuses = []
        retry_after = None
        last_body = b""
        for i in range(rate_limit_burst):
            req_headers = {**auth_headers, "Origin": allowed_origin, "Content-Type": "application/json"}
            forged_ip = f"198.51.100.{i + 1}"
            if "X-Forwarded-For" in req_headers:
                req_headers["X-Forwarded-For"] = f"{forged_ip}, " + req_headers["X-Forwarded-For"]
            else:
                req_headers["X-Forwarded-For"] = forged_ip
            st, hdrs, last_body = _send(f"{base}/api/query", method="POST", headers=req_headers, body=b"{}")
            statuses.append(st)
            query_statuses.append((st, _json_error_code(last_body)))
            if st == 429 and hdrs.get("retry-after"):
                retry_after = hdrs["retry-after"]
                break
        early_ok = all(s == 400 for s in statuses[:-1])
        limit_ok = bool(statuses) and statuses[-1] == 429 and early_ok and retry_after is not None and int(retry_after) >= 1
        record(
            "rate_limit_and_xff_anti_spoof",
            limit_ok,
            statuses[-1] if statuses else 0,
            f"statuses={statuses}, retry_after={retry_after}",
            last_body,
        )

    calls_after = provider_call_counter() if provider_call_counter is not None else None
    provider_calls_observed = (
        (calls_after - calls_before)
        if (calls_before is not None and calls_after is not None)
        else None
    )
    probes_all_pre_inference = all(
        st in _PRE_INFERENCE_REJECT_STATUSES
        and err_code not in {"provider_unavailable", "provider_rate_limit", "answer_validation_failed"}
        for st, err_code in query_statuses
    )
    passed_all = all(item["pass"] for item in checks) and probes_all_pre_inference
    if provider_calls_observed is not None:
        passed_all = passed_all and provider_calls_observed == 0

    return {
        "kind": "uet_staging_security_audit",
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "target": base,
        "origin": allowed_origin,
        "probes_all_pre_inference": probes_all_pre_inference,
        "provider_calls_verification": (
            "instrumented_exact" if provider_calls_observed is not None else "blackbox_pre_inference_only"
        ),
        "provider_calls_observed": provider_calls_observed,
        "pass": passed_all,
        "checks": checks,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--staging-token", help="Reads CAMPUSAI_STAGING_TOKEN env var when omitted")
    parser.add_argument("--check-rate-limit", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    staging_token = (args.staging_token or os.environ.get("CAMPUSAI_STAGING_TOKEN") or "").strip() or None
    report = run_security_audit(
        args.url,
        allowed_origin=args.origin,
        staging_token=staging_token,
        check_rate_limit=args.check_rate_limit,
    )
    payload = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    print(payload)
    if not report["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
