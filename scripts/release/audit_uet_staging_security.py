"""Zero-LLM staging & public backend security audit runner (H3.3)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import urllib.error
import urllib.request

_LEAK_MARKERS = ("Traceback (most recent call last)", "AIza", "GEMINI_API_KEY", "QUOTA_STORE_TOKEN")


def _send(url, *, method="GET", headers=None, body=None, timeout=15.0):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read()


def run_security_audit(
    base_url: str,
    *,
    allowed_origin: str,
    staging_token: str | None = None,
    proxy_headers: dict[str, str] | None = None,
    check_rate_limit: bool = False,
    rate_limit_burst: int = 7,
) -> dict:
    """Run zero-LLM security audit checks aligned with Master Plan v3.3 H3.3."""
    base = base_url.rstrip("/")
    base_headers = dict(proxy_headers or {})
    auth_headers = dict(base_headers)
    if staging_token:
        auth_headers["X-Staging-Token"] = staging_token

    checks = []

    def record(name, passed, status, detail, body_bytes=b""):
        text = body_bytes.decode("utf-8", errors="replace")
        leaked = [marker for marker in _LEAK_MARKERS if marker in text]
        checks.append({
            "name": name,
            "pass": bool(passed) and not leaked,
            "status": status,
            "detail": detail,
            "leaked_markers": leaked,
        })

    # 1. Staging auth lock if enabled
    if staging_token:
        st, _, b = _send(f"{base}/ready", method="GET", headers=base_headers)
        record("staging_unauthenticated_blocked", st == 401, st, "Expected 401 without X-Staging-Token", b)
        st, _, b = _send(
            f"{base}/ready",
            method="GET",
            headers={**base_headers, "X-Staging-Token": "wrong-staging-token-0000"},
        )
        record("staging_wrong_token_blocked", st == 401, st, "Expected 401 with wrong X-Staging-Token", b)

    # 2. Readiness accessible cleanly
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

    # 4. Foreign origin rejected (preflight and query)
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

    # 5. Oversized payload > 16 KiB rejected before inference (413)
    oversized = json.dumps({"question": "a" * 17000}).encode("utf-8")
    st, _, b = _send(
        f"{base}/api/query",
        method="POST",
        headers={**auth_headers, "Origin": allowed_origin, "Content-Type": "application/json"},
        body=oversized,
    )
    record("oversized_payload_413", st in (413, 429), st, "Expected 413 for >16KiB body", b)

    # 6. Malformed schema & >1500 char question rejected with 0 LLM calls (400/422)
    st, _, b = _send(
        f"{base}/api/query",
        method="POST",
        headers={**auth_headers, "Origin": allowed_origin, "Content-Type": "application/json"},
        body=json.dumps({"question": "q" * 1501}).encode("utf-8"),
    )
    record("overlong_question_rejected", st in (400, 422, 429), st, "Expected 400/422 for >1500 chars", b)

    # 7. Optional rate-limit burst verification (uses invalid JSON {} -> 0 LLM calls)
    if check_rate_limit:
        statuses = []
        retry_after = None
        last_body = b""
        for i in range(rate_limit_burst):
            req_headers = {**auth_headers, "Origin": allowed_origin, "Content-Type": "application/json"}
            if "X-Forwarded-For" in req_headers:
                req_headers["X-Forwarded-For"] = f"198.51.100.{i + 1}, " + req_headers["X-Forwarded-For"]
            else:
                req_headers["X-Forwarded-For"] = f"198.51.100.{i + 1}"
            st, hdrs, last_body = _send(f"{base}/api/query", method="POST", headers=req_headers, body=b"{}")
            statuses.append(st)
            if st == 429 and hdrs.get("retry-after"):
                retry_after = hdrs["retry-after"]
                break
        limit_ok = 429 in statuses and retry_after is not None and int(retry_after) >= 1
        record(
            "rate_limit_and_xff_anti_spoof",
            limit_ok,
            429 if limit_ok else (statuses[-1] if statuses else 0),
            f"statuses={statuses}, retry_after={retry_after}",
            last_body,
        )

    passed_all = all(item["pass"] for item in checks)
    return {
        "kind": "uet_staging_security_audit",
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "target": base,
        "origin": allowed_origin,
        "provider_calls": 0,
        "pass": passed_all,
        "checks": checks,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--staging-token")
    parser.add_argument("--check-rate-limit", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    report = run_security_audit(
        args.url,
        allowed_origin=args.origin,
        staging_token=args.staging_token,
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
